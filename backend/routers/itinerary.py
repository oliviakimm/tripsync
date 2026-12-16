"""일정 · 장소 · 여행 노트 — MongoDB (Nested Documents · Arrays)."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import CurrentUser
from db import get_pg, mongo
from deps import require_member

router = APIRouter(prefix="/api/trips/{trip_id}", tags=["itinerary"])


class Reservation(BaseModel):
    code: str | None = None
    provider: str | None = None
    detail: str | None = None


class ItemIn(BaseModel):
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    place: str = Field(min_length=1, max_length=100)
    category: str = "관광"
    memo: str | None = None
    reservation: Reservation | None = None
    done: bool = False


class DayTitle(BaseModel):
    title: str = Field(max_length=50)


class PlaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: str = "관광지"
    address: str | None = None
    tags: list[str] = []
    memo: str | None = None
    must_visit: bool = False
    location: dict | None = None          # {"lat": .., "lng": ..}
    extra: dict = {}                      # 장소 종류마다 다른 자유 필드 (영업시간, 메뉴, 입장료 ...)


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    tags: list[str] = []


def _check(conn, trip_id, uid):
    return require_member(conn, trip_id, uid)


# ---------------------------------------------------------------- 일정
@router.get("/itinerary")
def get_itinerary(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    days = list(mongo().itineraries.find({"trip_id": trip_id}, {"_id": 0}).sort("day", 1))
    for d in days:
        d["items"] = sorted(d.get("items", []), key=lambda x: x.get("time", ""))
    return days


@router.put("/itinerary/{day}")
def rename_day(trip_id: int, day: int, body: DayTitle, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    r = mongo().itineraries.update_one({"trip_id": trip_id, "day": day}, {"$set": {"title": body.title}})
    if not r.matched_count:
        raise HTTPException(404, "해당 날짜가 없습니다.")
    return {"ok": True}


@router.post("/itinerary/{day}/items", status_code=201)
def add_item(trip_id: int, day: int, body: ItemIn, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    item = {"item_id": uuid.uuid4().hex[:12], **body.model_dump(exclude_none=True)}
    r = mongo().itineraries.update_one({"trip_id": trip_id, "day": day}, {"$push": {"items": item}})
    if not r.matched_count:
        raise HTTPException(404, "해당 날짜가 없습니다.")
    return item


@router.put("/itinerary/{day}/items/{item_id}")
def update_item(trip_id: int, day: int, item_id: str, body: ItemIn, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    new = {"item_id": item_id, **body.model_dump(exclude_none=True)}
    r = mongo().itineraries.update_one(
        {"trip_id": trip_id, "day": day, "items.item_id": item_id},
        {"$set": {"items.$": new}},                   # positional operator 로 배열 원소 교체
    )
    if not r.matched_count:
        raise HTTPException(404, "일정을 찾을 수 없습니다.")
    return new


@router.patch("/itinerary/{day}/items/{item_id}/toggle")
def toggle_item(trip_id: int, day: int, item_id: str, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    col = mongo().itineraries
    doc = col.find_one({"trip_id": trip_id, "day": day, "items.item_id": item_id}, {"items.$": 1})
    if not doc:
        raise HTTPException(404, "일정을 찾을 수 없습니다.")
    done = not doc["items"][0].get("done", False)
    col.update_one({"trip_id": trip_id, "day": day, "items.item_id": item_id}, {"$set": {"items.$.done": done}})
    return {"done": done}


@router.delete("/itinerary/{day}/items/{item_id}")
def delete_item(trip_id: int, day: int, item_id: str, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    mongo().itineraries.update_one({"trip_id": trip_id, "day": day}, {"$pull": {"items": {"item_id": item_id}}})
    return {"ok": True}


# ---------------------------------------------------------------- 장소
@router.get("/destinations")
def list_places(trip_id: int, tag: str | None = None, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    flt = {"trip_id": trip_id}
    if tag:
        flt["tags"] = tag                              # 배열 필드 검색
    docs = list(mongo().destinations.find(flt).sort([("must_visit", -1), ("name", 1)]))
    for d in docs:
        d["id"] = str(d.pop("_id"))
    return docs


@router.post("/destinations", status_code=201)
def add_place(trip_id: int, body: PlaceIn, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    doc = {"trip_id": trip_id, **body.model_dump(exclude_none=True), "created_by": user["uid"]}
    res = mongo().destinations.insert_one(doc)
    return {"id": str(res.inserted_id)}


@router.delete("/destinations/{place_id}")
def delete_place(trip_id: int, place_id: str, user=CurrentUser, conn=Depends(get_pg)):
    from bson import ObjectId
    _check(conn, trip_id, user["uid"])
    mongo().destinations.delete_one({"_id": ObjectId(place_id), "trip_id": trip_id})
    return {"ok": True}


# ---------------------------------------------------------------- 여행 노트
@router.get("/notes")
def list_notes(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    names = {r["user_id"]: r["name"] for r in conn.execute(
        "SELECT u.user_id, u.name FROM trip_members tm JOIN users u USING(user_id) WHERE tm.trip_id=%s",
        (trip_id,)).fetchall()}
    docs = list(mongo().travel_notes.find({"trip_id": trip_id}).sort("created_at", -1))
    for d in docs:
        d["id"] = str(d.pop("_id"))
        d["author_name"] = names.get(d.get("author_id"), "?")    # PostgreSQL 사용자 이름과 통합
    return docs


@router.post("/notes", status_code=201)
def add_note(trip_id: int, body: NoteIn, user=CurrentUser, conn=Depends(get_pg)):
    _check(conn, trip_id, user["uid"])
    doc = {"trip_id": trip_id, "author_id": user["uid"], "content": body.content, "tags": body.tags,
           "created_at": datetime.now(timezone.utc).isoformat()}
    res = mongo().travel_notes.insert_one(doc)
    return {"id": str(res.inserted_id)}


@router.delete("/notes/{note_id}")
def delete_note(trip_id: int, note_id: str, user=CurrentUser, conn=Depends(get_pg)):
    from bson import ObjectId
    _check(conn, trip_id, user["uid"])
    mongo().travel_notes.delete_one({"_id": ObjectId(note_id), "trip_id": trip_id})
    return {"ok": True}
