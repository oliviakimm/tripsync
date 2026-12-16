/* =====================================================================
   TripSync Frontend — Vanilla JS SPA (HTML / CSS / JavaScript)
   FastAPI 백엔드와 fetch 로 통신한다.
   ===================================================================== */
// UI 를 별도 주소에 배포할 때는 API 서버 주소를 여기에 적는다. (같은 서버면 빈 문자열)
const API_BASE = window.TRIPSYNC_API || "";

const S = { token: localStorage.getItem("ts_token"), user: null, trips: [], trip: null,
            categories: [], rates: [], expFilter: null };
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SYM = { KRW: "₩", HKD: "HK$", USD: "$", JPY: "¥", EUR: "€", CNY: "CN¥", HUF: "Ft ", TWD: "NT$", THB: "฿" };
const NODEC = ["KRW", "JPY", "HUF"];
function money(v, cur = S.trip?.base_currency || "KRW", sign = false) {
  const n = Number(v || 0);
  const d = NODEC.includes(cur) ? 0 : (Math.round(n * 100) % 100 === 0 ? 0 : 2);
  const s = Math.abs(n).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
  return `${n < 0 ? "−" : sign && n > 0 ? "+" : ""}${SYM[cur] || cur + " "}${s}`;
}
const fmtDate = (d) => { const x = new Date(d + "T00:00:00"); return `${x.getMonth() + 1}.${x.getDate()} (${"일월화수목금토"[x.getDay()]})`; };
const initials = (n) => { n = (n || "?").trim(); return /^[A-Za-z]/.test(n) ? n[0].toUpperCase() + (n[1] || "").toLowerCase() : n.slice(-2); };

// ---------------------------------------------------------------- API
async function api(path, opts = {}) {
  const res = await fetch(API_BASE + path, {
    method: opts.method || "GET",
    headers: { "Content-Type": "application/json", ...(S.token ? { Authorization: "Bearer " + S.token } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/api/auth")) { logout(); throw new Error("로그인이 필요합니다."); }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : "요청 실패");
  }
  return data;
}
function toast(msg, bad = false) {
  const t = $("#toast"); t.textContent = msg; t.className = bad ? "bad" : "";
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), 2600);
}
const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message, true); } };

// ---------------------------------------------------------------- Tooltip (차트 hover)
document.addEventListener("mousemove", (e) => {
  const el = e.target.closest?.("[data-tip]"); const tip = $("#tip");
  if (!el) { tip.classList.add("hidden"); return; }
  tip.innerHTML = el.dataset.tip; tip.classList.remove("hidden");
  const w = tip.offsetWidth; tip.style.left = Math.min(e.clientX + 14, innerWidth - w - 10) + "px"; tip.style.top = e.clientY + 14 + "px";
});

// ---------------------------------------------------------------- Auth
let signupMode = false;
function showLogin() {
  $("#app").classList.add("hidden"); $("#login").classList.remove("hidden");
}
function logout() { close(); S.trip=null; S.previews=[]; $("b",bell).hidden=true; S.token = null; localStorage.removeItem("ts_token"); location.hash = ""; showLogin(); }
$("#logout").onclick = logout;
$("#auth-switch").onclick = (e) => {
  e.preventDefault(); signupMode = !signupMode;
  $("#name-wrap").classList.toggle("hidden", !signupMode);
  $("#auth-title").textContent = signupMode ? "회원가입" : "로그인";
  $("#auth-btn").textContent = signupMode ? "가입하고 시작하기" : "로그인";
  $("#auth-switch").textContent = signupMode ? "로그인" : "회원가입";
  $("#auth-switch-text").textContent = signupMode ? "이미 계정이 있나요?" : "계정이 없나요?";
};
$$("[data-demo]").forEach((a) => (a.onclick = () => { $("#auth-user").value = a.dataset.demo; $("#auth-pw").value = "tripsync123"; }));
$("#auth-form").onsubmit = async (e) => {
  e.preventDefault(); $("#auth-err").textContent = "";
  try {
    const body = { username: $("#auth-user").value.trim(), password: $("#auth-pw").value };
    if (signupMode) { body.name = $("#auth-name").value; body.email = $("#auth-email").value || null; }
    const r = await api(signupMode ? "/api/auth/signup" : "/api/auth/login", { method: "POST", body });
    S.token = r.token; localStorage.setItem("ts_token", r.token);
    await boot();
  } catch (err) { $("#auth-err").textContent = err.message; }
};

// ---------------------------------------------------------------- Shell
const ICONS = {
  trips: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 7h18v13H3zM8 7V4h8v3"/></svg>',
  overview: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
  itinerary: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/></svg>',
  expenses: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/></svg>',
  settlements: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 8h14l-3-3M20 16H6l3 3"/></svg>',
  analytics: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
};
const NAV = [["overview", "Overview"], ["itinerary", "Itinerary"], ["expenses", "Expenses"], ["settlements", "Settlements"], ["analytics", "Analytics"]];

function renderNav(page) {
  const id = S.trip?.trip_id;
  $("#nav").innerHTML =
    `<a class="nav ${page === "trips" ? "on" : ""}" href="#/trips">${ICONS.trips}내 여행</a>` +
    (id ? NAV.map(([k, l]) => `<a class="nav ${page === k ? "on" : ""}" href="#/trip/${id}/${k}">${ICONS[k]}${l}</a>`).join("") : "");
  $("#cur-trip").textContent = S.trip ? S.trip.title : "여행 선택";
}
$("#trip-switch").onclick = () => (location.hash = "#/trips");

async function boot() {
  if (!S.token) return showLogin();
  try { S.user = await api("/api/auth/me"); } catch { return showLogin(); }
  [S.categories, S.rates] = await Promise.all([api("/api/categories"), api("/api/exchange-rates")]);
  $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
  guard(notices)(); // 로그인 후 대기 중인 초대 수 표시
  $("#me-name").textContent = S.user.name; $("#me-mail").textContent = "@" + S.user.username; $("#me-av").textContent = initials(S.user.name);
  route();
}
window.addEventListener("hashchange", () => S.token && route());

async function route() {
  const m = location.hash.match(/^#\/trip\/(\d+)\/(\w+)/);
  const view = $("#view");
  try {
    if (!m) { S.trip = null; renderNav("trips"); return await pageTrips(view); }
    const [, id, page] = m;
    if (!S.trip || S.trip.trip_id !== +id) S.trip = await api(`/api/trips/${id}`);
    renderNav(page);
    S.previews = await api("/api/trips/previews");
    await ({ overview: pageOverview, itinerary: pageItinerary, expenses: pageExpenses, settlements: pageSettlements, analytics: pageAnalytics }[page] || pageOverview)(view);
    view.insertAdjacentHTML("afterbegin", tripTabs(page));
  } catch (e) { view.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  window.scrollTo(0, 0);
}
const refreshTrip = async () => { S.trip = await api(`/api/trips/${S.trip.trip_id}`); };
const head = (title, sub, right = "") =>
  `<div class="page-head"><div><h1>${esc(title)}</h1><div class="sub">${sub}</div></div><div class="row" style="flex:none">${right}</div></div>`;
const tripSub = () => `${S.trip.members.length}명의 여행자 · ${esc(S.trip.destination)} · ${fmtDate(S.trip.start_date)} – ${fmtDate(S.trip.end_date)} · ${S.trip.base_currency} 기준`;

// ================================================================= 내 여행 목록
const STATUS = { upcoming: "여행 전", ongoing: "여행 중", done: "다녀옴" };
const coverStyle = (p) => (p.cover ? `background-image:url('${esc(p.cover)}')` : "");
const balText = (b, cur) => (b === 0 ? "정산 완료" : `${b > 0 ? "받을 돈" : "보낼 돈"} ${money(Math.abs(b), cur)}`);
const avatars = (names, max = 5) => names.slice(0, max).map((n) => `<span class="avatar sm" title="${esc(n)}">${esc(initials(n))}</span>`).join("");

/* 여행 미리보기 카드 — 탭에 마우스를 올리면 클릭하지 않아도 보인다 */
function previewCard(p) {
  const pct = p.budget ? Math.min(100, (p.total_spent / p.budget) * 100) : 0;
  return `<div class="tprev" role="tooltip">
    <div class="tprev-cover ${p.cover ? "" : "nocover"}" style="${coverStyle(p)}">${p.cover ? "" : `<span>${esc(p.destination)}</span>`}</div>
    <div class="tprev-body">
      <div class="tprev-top"><b>${esc(p.title)}</b><span class="chip ${p.status === "ongoing" ? "y" : ""}">${STATUS[p.status]}</span></div>
      <div class="tprev-sub">${esc(p.destination)} · ${fmtDate(p.start_date)} – ${fmtDate(p.end_date)}</div>
      <div class="tprev-av">${avatars(p.members)}<span>${p.members.length}명</span></div>
      <div class="tprev-line"><span>총 지출</span><b class="num">${money(p.total_spent, p.base_currency)}</b></div>
      <div class="budget-track"><div style="width:${pct}%"></div></div>
      <div class="tprev-sub">예산 ${money(p.budget, p.base_currency)} 중 ${pct.toFixed(0)}% · 경비 ${p.expense_count}건</div>
      ${p.top_category ? `<div class="tprev-line"><span class="tprev-cat">${catBadge(p.top_category.icon, p.top_category.color, 24)}가장 큰 지출</span><b>${esc(p.top_category.name)}</b></div>` : ""}
      <div class="tprev-line"><span>내 정산</span><b class="num">${balText(p.my_balance, p.base_currency)}</b></div>
      <div class="tprev-line"><span>일정</span><b>${p.itinerary.done} / ${p.itinerary.items} 완료</b></div>
      ${p.itinerary.next ? `<div class="tprev-sub">다음: ${esc(p.itinerary.next)}</div>` : ""}
    </div></div>`;
}
function tripTabs(page) {
  const list = S.previews || [], n = list.length;
  return `<nav class="trip-tabs" aria-label="내 여행 탭">${list.map((p, i) => `
    <a class="ttab ${S.trip && p.trip_id === S.trip.trip_id ? "on" : ""} ${n > 3 && i >= n - 2 ? "r" : ""}" href="#/trip/${p.trip_id}/${page}">
      <span class="ttab-thumb ${p.cover ? "" : "nocover"}" style="${coverStyle(p)}">${p.cover ? "" : esc(p.destination.slice(0, 2))}</span>
      <span class="ttab-txt"><b>${esc(p.title)}</b><small>${fmtDate(p.start_date)} · ${p.members.length}명</small></span>
      ${previewCard(p)}</a>`).join("")}
    <a class="ttab add" href="#/trips">+ 새 여행</a></nav>`;
}

// ================================================================= 내 여행 목록
async function pageTrips(v) {
  S.previews = await api("/api/trips/previews");
  v.innerHTML = head(`${S.user.name}님의 여행`, "카드에서 바로 지출 · 정산 · 일정 진행 상황을 확인하세요.", `<button class="btn primary" id="new-trip">+ 새 여행 만들기</button>`) +
    `<div class="trip-grid">${S.previews.map((p) => {
      const pct = p.budget ? Math.min(100, (p.total_spent / p.budget) * 100) : 0;
      return `<div class="trip-card" data-id="${p.trip_id}">
        <div class="tc-cover ${p.cover ? "" : "nocover"}" style="${coverStyle(p)}">${p.cover ? "" : `<span class="tc-dest">${esc(p.destination)}</span>`}<span class="chip tc-status">${STATUS[p.status]}</span></div>
        <div class="tc-body">
          <h3>${esc(p.title)}</h3>
          <div class="meta">${esc(p.destination)} · ${fmtDate(p.start_date)} – ${fmtDate(p.end_date)}</div>
          <div class="spent"><span>총 지출 <b style="color:var(--ink)">${money(p.total_spent, p.base_currency)}</b></span><span>예산 ${money(p.budget, p.base_currency)}</span></div>
          <div class="budget-track"><div style="width:${pct}%"></div></div>
          <div class="tc-foot"><span class="tprev-av">${avatars(p.members, 4)}</span>
            ${p.top_category ? `<span class="tc-cat">${catBadge(p.top_category.icon, p.top_category.color, 26)}${esc(p.top_category.name)}</span>` : ""}</div>
          <div class="tc-bal">${balText(p.my_balance, p.base_currency)} · 일정 ${p.itinerary.done}/${p.itinerary.items}</div>
        </div>
      </div>`; }).join("")}
      <div class="trip-card new" id="new-trip2">+ 새 여행 만들기</div></div>`;
  $$(".trip-card[data-id]").forEach((c) => (c.onclick = () => (location.hash = `#/trip/${c.dataset.id}/overview`)));
  $("#new-trip").onclick = $("#new-trip2").onclick = tripModal;
}

function tripModal() {
  const today = new Date().toISOString().slice(0, 10);
  const m = modal(`<h2>새 여행 만들기</h2><div class="muted">아이디 또는 이메일로 초대하거나 이름만 입력해 바로 추가하세요.</div>
    <label class="f">여행 이름</label><input class="input" id="t-title" placeholder="예) Hong Kong '26" />
    <div class="row"><div><label class="f">여행지</label><input class="input" id="t-dest" placeholder="홍콩" /></div>
      <div><label class="f">기준 통화</label><select class="input" id="t-cur">${S.rates.map((r) => `<option ${r.currency === "KRW" ? "selected" : ""}>${r.currency}</option>`).join("")}</select></div></div>
    <div class="row"><div><label class="f">시작일</label><input class="input" type="date" id="t-start" value="${today}" /></div>
      <div><label class="f">종료일</label><input class="input" type="date" id="t-end" value="${today}" /></div></div>
    <label class="f">예산 (기준 통화)</label><input class="input" type="number" id="t-budget" min="0" value="0" />
    <label class="f">동행자 <span class="faint">(이름 · TripSync 아이디 또는 이메일, 아이디는 비워도 됨)</span></label><div id="t-comp"></div>
    <button class="btn ghost sm" id="t-add">+ 동행자 추가</button>
    <div class="err" id="t-err"></div>
    <div class="actions"><button class="btn" data-close>취소</button><button class="btn primary" id="t-save">만들기</button></div>`);
  const addRow = () => $("#t-comp", m).insertAdjacentHTML("beforeend",
    `<div class="row" style="margin-bottom:6px"><input class="input c-name" placeholder="이름" /><input class="input c-mail" placeholder="아이디 (예: minji)" autocapitalize="off" /></div>`);
  addRow(); $("#t-add", m).onclick = addRow;
  $("#t-save", m).onclick = async () => {
    try {
      const companions = $$(".row", $("#t-comp", m)).map((r) => ({ name: $(".c-name", r).value.trim(), account: $(".c-mail", r).value.trim() })).filter((c) => c.name || c.account);
      const r = await api("/api/trips", { method: "POST", body: {
        title: $("#t-title", m).value, destination: $("#t-dest", m).value, base_currency: $("#t-cur", m).value,
        start_date: $("#t-start", m).value, end_date: $("#t-end", m).value, budget: +$("#t-budget", m).value || 0, companions } });
      close(); toast("여행이 만들어졌어요 ✈️");
      const sent=(r.sent || []).filter(i=>i.invited);
      if(sent.length)modal(`<h2>여행 초대</h2>${sent.map(i=>i.code?`<p>${esc(i.invited)}님에게 직접 공유할 초대 코드</p><input class="input" readonly value="${esc(i.code)}">`:`<p>${esc(i.invited)}님에게 초대를 보냈어요.</p>`).join("")}<div class="actions"><button class="btn primary" data-close>닫기</button></div>`); location.hash = `#/trip/${r.trip_id}/overview`;
    } catch (e) { $("#t-err", m).textContent = e.message; }
  };
}


// ================================================================= Overview
async function pageOverview(v) {
  const o = await api(`/api/trips/${S.trip.trip_id}/overview`);
  const cur = S.trip.base_currency, pct = o.trip.budget ? Math.min(100, (o.total_spent / o.trip.budget) * 100) : 0;
  const myLabel = o.my_balance > 0 ? "내가 받을 금액" : o.my_balance < 0 ? "내가 보낼 금액" : "정산 상태";
  const nx = o.itinerary.next;
  const cover = S.trip.cover;
  v.innerHTML = head(o.trip.title, tripSub(), `<button class="btn ghost" id="edit-trip">수정</button><button class="btn primary" id="add-exp">+ 경비 추가</button>`) +
    `<div class="trip-hero ${cover ? "" : "nocover"}" style="${cover ? `background-image:url('${esc(cover)}')` : ""}">
      ${cover ? "" : `<span class="hero-dest">${esc(S.trip.destination)}</span>`}
      <div class="hero-act"><button class="btn sm" id="cover-btn">${cover ? "대표 사진 바꾸기" : "+ 대표 사진 추가"}</button>${cover ? `<button class="btn sm" id="cover-del">삭제</button>` : ""}</div>
      <input type="file" accept="image/*" id="cover-file" hidden /></div>
    <div class="kpis">
      <div class="kpi"><small>총 여행 경비</small><div class="v num">${money(o.total_spent)}</div><div class="s">1인 평균 ${money(o.per_person)}</div></div>
      <div class="kpi"><small>남은 예산</small><div class="v num" style="${o.remaining_budget < 0 ? "color:var(--bad)" : ""}">${money(o.remaining_budget)}</div>
        <div class="budget-track" title="예산 사용률"><div style="width:${pct}%"></div></div><div class="s">예산 ${money(o.trip.budget)} 중 ${pct.toFixed(0)}% 사용</div></div>
      <div class="kpi y"><small>${myLabel}</small><div class="v num">${o.my_balance === 0 ? "정산 완료" : money(Math.abs(o.my_balance))}</div><div class="s"><a href="#/trip/${S.trip.trip_id}/settlements" style="color:var(--accent-ink)">정산 보기 →</a></div></div>
      <div class="kpi"><small>일정 진행</small><div class="v num">${o.itinerary.done} / ${o.itinerary.items}</div><div class="s">${nx ? `다음: Day ${nx.day} ${esc(nx.time)} ${esc(nx.place)}` : "모든 일정 완료"}</div></div>
    </div>
    <div class="grid2">
      <div class="card"><h3>최근 지출 <a class="btn ghost sm" href="#/trip/${S.trip.trip_id}/expenses">전체 보기</a></h3>
        ${o.recent.length ? o.recent.map((e) => `<div class="list-row">
          ${catBadge(e.icon, e.color)}<div class="grow"><div class="t">${esc(e.title)}</div><div class="m">${esc(e.category)} · ${esc(e.paid_by_name)} 결제 · ${fmtDate(e.spent_at)}</div></div>
          <div class="amt num">${money(e.amount_base)}${e.currency !== cur ? `<small>${money(e.amount, e.currency)}</small>` : ""}</div></div>`).join("") : `<div class="empty">아직 경비가 없어요</div>`}
      </div>
      <div class="card"><h3>카테고리별 지출 비중</h3>${catBars(o.by_category)}</div>
    </div>
    <div class="grid2e" style="margin-top:26px">
      <div class="card"><h3>동행자 <button class="btn ghost sm" id="add-mem">+ 추가</button></h3>
        ${S.trip.members.map((m) => `<div class="list-row"><div class="avatar sm">${esc(initials(m.name))}</div>
          <div class="grow"><div class="t">${esc(m.name)} ${m.role === "owner" ? '<span class="chip y">owner</span>' : ""}</div><div class="m">${m.username ? "@" + esc(m.username) : esc(m.email || "")}${m.has_account ? "" : `${m.email ? " · " : ""}미가입 동행자`}</div></div>
          ${m.role !== "owner" ? `<button class="icon-btn" data-rm="${m.user_id}" title="삭제">✕</button>` : ""}</div>`).join("")}
      </div>
      <div class="card"><h3>여행 메모 · 장소 <a class="btn ghost sm" href="#/trip/${S.trip.trip_id}/itinerary">일정으로 →</a></h3>
        <div class="stat-line"><span class="muted">저장한 장소</span><b>${o.places}곳</b></div>
        <div class="stat-line"><span class="muted">여행 노트</span><b>${o.notes}개</b></div>
        <div class="stat-line"><span class="muted">여행 일수</span><b>${o.itinerary.days}일</b></div>
        <div class="stat-line"><span class="muted">1인 1일 평균</span><b>${money(o.per_person / (o.itinerary.days || 1))}</b></div>
      </div>
    </div>`;
  $("#add-exp").onclick = () => expenseModal();
  $("#add-mem").onclick = memberModal;
  $("#edit-trip").onclick = () => editTripHead(v, o.recent.length);
  if (S.trip.my_role === "owner") {
    const deleteTripBtn = document.createElement("button");
    
    deleteTripBtn.className = "btn sm danger";
    deleteTripBtn.textContent = "여행 삭제";
    
    document.querySelector(".hero-act").appendChild(deleteTripBtn);
    
    deleteTripBtn.onclick = guard(async () => {
      const tripId = S.trip.trip_id;
      const tripTitle = S.trip.title;
    
      if (!confirm(
        `"${tripTitle}" 여행을 삭제하시겠습니까?\n\n모든 경비와 일정이 삭제되며 복구할 수 없습니다.`
      )) return;
    
      await api(`/api/trips/${tripId}`, {
        method: "DELETE"
      });
    
      toast("여행이 삭제되었습니다.");
      location.hash = "#/trips";
    });
  }
  showTripCode(v,o);
  setupFrame(cover);
  $("#cover-btn").onclick = () => $("#cover-file").click();
  if ($("#cover-del")) $("#cover-del").onclick = guard(async () => { await api(`/api/trips/${S.trip.trip_id}/cover`, { method: "DELETE" }); await refreshTrip(); route(); });
  $("#cover-file").onchange = guard(async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const image = await shrinkImage(f, 1400);           // 화면에서 줄여서 MongoDB 에 저장
    e.target.value=""; await editFrame(image);
  });

  $$("[data-rm]").forEach((b) => (b.onclick = guard(async () => {
    if (!confirm("이 동행자를 삭제할까요?")) return;
    await api(`/api/trips/${S.trip.trip_id}/members/${b.dataset.rm}`, { method: "DELETE" }); await refreshTrip(); route();
  })));
}
// Overview 상단 여행 정보(이름 · 여행지 · 기간 · 기준 통화 · 예산)를 그 자리에서 수정
function editTripHead(v, expenseCount) {
  const t = S.trip, ph = $(".page-head", v);
  const d = (x) => String(x).slice(0, 10);
  const locked = expenseCount > 0;   // 경비가 있으면 기준 통화는 고정 (이미 환산된 금액이 바뀌기 때문)
  ph.classList.add("editing");
  ph.innerHTML = `<div class="trip-edit">
      <label class="f">여행 이름</label><input class="input te-title" id="te-title" maxlength="100" value="${esc(t.title)}" />
      <div class="te-grid">
        <div><label class="f">여행지</label><input class="input" id="te-dest" maxlength="100" value="${esc(t.destination)}" /></div>
        <div><label class="f">시작일</label><input class="input" type="date" id="te-start" value="${d(t.start_date)}" /></div>
        <div><label class="f">종료일</label><input class="input" type="date" id="te-end" value="${d(t.end_date)}" /></div>
        <div><label class="f">기준 통화</label><select class="input" id="te-cur" ${locked ? "disabled" : ""}>${S.rates.map((r) => `<option ${r.currency === t.base_currency ? "selected" : ""}>${r.currency}</option>`).join("")}</select></div>
        <div><label class="f">예산 (${esc(t.base_currency)})</label><input class="input" type="number" id="te-budget" min="0" step="any" value="${+t.budget || 0}" /></div>
      </div>
      <div class="m faint">${t.members.length}명의 여행자 · 동행자는 아래 '동행자' 카드에서 추가/삭제할 수 있어요.${locked ? " 경비가 있는 여행은 기준 통화를 바꿀 수 없어요." : ""}</div>
      <div class="err" id="te-err"></div>
      <div class="row te-actions"><button class="btn" id="te-cancel">취소</button><button class="btn primary" id="te-save">변경 사항 적용</button></div>
    </div>`;
  $("#te-title", ph).focus();
  $("#te-cancel", ph).onclick = () => route();
  $("#te-save", ph).onclick = async (e) => {
    const body = { title: $("#te-title", ph).value.trim(), destination: $("#te-dest", ph).value.trim(),
      start_date: $("#te-start", ph).value, end_date: $("#te-end", ph).value, budget: +$("#te-budget", ph).value || 0 };
    if (!locked) body.base_currency = $("#te-cur", ph).value;
    if (!body.title || !body.destination) return ($("#te-err", ph).textContent = "여행 이름과 여행지를 입력해 주세요.");
    if (!body.start_date || !body.end_date) return ($("#te-err", ph).textContent = "시작일과 종료일을 입력해 주세요.");
    if (body.end_date < body.start_date) return ($("#te-err", ph).textContent = "종료일이 시작일보다 빠릅니다.");
    e.target.disabled = true;
    try {
      await api(`/api/trips/${t.trip_id}`, { method: "PUT", body });
      await refreshTrip(); toast("여행 정보를 수정했어요"); route();
    } catch (err) { $("#te-err", ph).textContent = err.message; e.target.disabled = false; }
  };
  ph.onkeydown = (e) => { if (e.key === "Escape") route(); if (e.key === "Enter" && e.target.tagName === "INPUT") $("#te-save", ph).click(); };
}
function shrinkImage(file, max) {
  return new Promise((ok, no) => {
    const img = new Image();
    img.onload = () => { const k = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(img.src); ok(c.toDataURL("image/jpeg", 0.82)); };
    img.onerror = () => no(new Error("이미지를 읽을 수 없어요"));
    img.src = URL.createObjectURL(file);
  });
}
function catBars(cats) {
  const emojis = {
    plane: "✈️",
    "bed-double": "🛏️",
    utensils: "🍽️",
    coffee: "☕",
    "train-front": "🚆",
    ticket: "🎟️",
    "shopping-bag": "🛍️",
    ellipsis: "📦"
  };

  if (!cats.length)
    return `<div class="empty">지출이 생기면 비중이 표시돼요</div>`;

  const tot = cats.reduce((s, c) => s + c.total, 0);

  return cats.map((c) => {
    const p = (c.total / tot) * 100;
    const emoji = emojis[c.icon] || emojis[CAT_ICON[c.name]] || "📦";

    return `
      <div class="cbar"
        data-tip="${esc(c.name)} · ${money(c.total)} · ${p.toFixed(1)}%">
        <div class="top">
          <span>
            <span class="category-emoji" aria-hidden="true">${esc(emoji)}</span>
            ${esc(c.name)}
          </span>
          <span class="num">
            <b>${p.toFixed(0)}%</b>&nbsp;
            <span class="faint">${money(c.total)}</span>
          </span>
        </div>
        <div class="track">
          <div style="width:${p}%;background:${c.color}"></div>
        </div>
      </div>
    `;
  }).join("");
}
function memberModal() {
  const m = modal(`<h2>동행자 추가</h2><div class="muted">아이디나 이메일로 초대해요. 미가입자는 초대 코드를 공유하고, 이름만 입력하면 바로 추가돼요.</div>
    <label class="f">이름</label><input class="input" id="m-name" /><label class="f">아이디 또는 이메일 <span class="faint">(선택)</span></label><input class="input" id="m-mail" placeholder="예) haeun" autocapitalize="off" />
    <div class="err" id="m-err"></div><div class="actions"><button class="btn" data-close>취소</button><button class="btn primary" id="m-save">추가</button></div>`);
  $("#m-save", m).onclick = async () => {
    try { const reply=await api(`/api/trips/${S.trip.trip_id}/members`, { method: "POST", body: { name: $("#m-name", m).value, account: $("#m-mail", m).value } });
      close(); if(reply.invited) return inviteResult(reply); await refreshTrip(); route(); toast("동행자를 추가했어요"); } catch (e) { $("#m-err", m).textContent = e.message; }
  };
}
// ================================================================= Itinerary (MongoDB)
const ITEM_CATS = ["관광", "식사", "카페", "교통", "항공", "숙소", "쇼핑", "기타"];
async function pageItinerary(v) {
  const id = S.trip.trip_id;
  const [days, places, notes] = await Promise.all([api(`/api/trips/${id}/itinerary`), api(`/api/trips/${id}/destinations`), api(`/api/trips/${id}/notes`)]);
  v.innerHTML = head("일정", tripSub()) +
    `<div class="days">${days.map((d) => `<div class="day">
      <div class="day-head"><div><b>Day ${d.day}${d.title ? " · " + esc(d.title) : ""}</b><small>${fmtDate(d.date)}</small></div>
        <div class="act"><button class="icon-btn" data-rename="${d.day}" title="제목 변경">✎</button><button class="btn sm" data-add="${d.day}" title="일정 추가">+</button></div></div>
      <div class="tl">${d.items.length ? d.items.map((it) => `<div class="tl-item ${it.done ? "done" : ""}">
        <div class="check ${it.done ? "on" : ""}" data-toggle="${d.day}|${it.item_id}" title="완료 표시"></div>
        <div class="tl-time num">${esc(it.time)}</div>
        <div class="tl-body"><div class="tl-place">${esc(it.place)}</div>
          ${it.memo ? `<div class="tl-memo">${esc(it.memo)}</div>` : ""}
          ${it.reservation ? `<div class="tl-res">${icon("ticket", 13)} ${esc(it.reservation.provider || "")} ${esc(it.reservation.code || "")}</div>` : ""}
          <div style="margin-top:5px"><span class="chip">${icon(CAT_ICON[it.category] || "ellipsis", 13)} ${esc(it.category)}</span></div></div>
        <div class="tl-act"><button class="icon-btn" data-edit="${d.day}|${it.item_id}" title="수정">✎</button><button class="icon-btn" data-del="${d.day}|${it.item_id}" title="삭제">✕</button></div>
      </div>`).join("") : `<div class="empty" style="padding:16px 0">일정을 추가해 보세요</div>`}</div></div>`).join("")}</div>
    <div class="grid2e" style="margin-top:30px">
      <div class="card"><h3>가고 싶은 장소 <button class="btn ghost sm" id="add-place">+ 장소</button></h3>
        ${places.length ? places.map((p) => `<div class="place-card"><div class="row" style="align-items:flex-start"><div>
          <b>${p.must_visit ? "⭐ " : ""}${esc(p.name)}</b> <span class="chip">${esc(p.type)}</span>
          <div class="faint" style="font-size:12px;margin-top:3px">${esc(p.address || "")}</div></div>
          <button class="icon-btn" style="flex:none" data-delplace="${p.id}">✕</button></div>
          <div style="margin-top:6px">${(p.tags || []).map((t) => `<span class="chip y">#${esc(t)}</span>`).join(" ")}</div>
          ${p.extra && Object.keys(p.extra).length ? `<div class="kv">${Object.entries(p.extra).map(([k, val]) => `<b>${esc(k)}</b> ${esc(Array.isArray(val) ? val.join(", ") : val)}`).join("<br>")}</div>` : ""}
          ${p.memo ? `<div class="kv">${esc(p.memo)}</div>` : ""}</div>`).join("") : `<div class="empty">저장한 장소가 없어요</div>`}
      </div>
      <div class="card"><h3>여행 노트</h3>
        <div class="row" style="margin-bottom:12px"><input class="input" id="note-in" placeholder="팁이나 메모를 남겨 공유하세요" /><button class="btn dark" style="flex:none" id="note-add">등록</button></div>
        ${notes.map((n) => `<div class="note">${esc(n.content)}<div class="by">${esc(n.author_name)} · ${(n.tags || []).map((t) => "#" + esc(t)).join(" ")}
          <button class="icon-btn" style="float:right;padding:0 4px" data-delnote="${n.id}">✕</button></div></div>`).join("") || `<div class="empty">아직 노트가 없어요</div>`}
      </div></div>`;
  const base = `/api/trips/${id}`;
  const find = (day, iid) => days.find((d) => d.day === +day).items.find((x) => x.item_id === iid);
  $$("[data-add]").forEach((b) => (b.onclick = () => itemModal(+b.dataset.add)));
  $$("[data-edit]").forEach((b) => (b.onclick = () => { const [d, i] = b.dataset.edit.split("|"); itemModal(+d, find(d, i)); }));
  $$("[data-toggle]").forEach((b) => (b.onclick = guard(async () => { const [d, i] = b.dataset.toggle.split("|"); await api(`${base}/itinerary/${d}/items/${i}/toggle`, { method: "PATCH" }); route(); })));
  $$("[data-del]").forEach((b) => (b.onclick = guard(async () => { const [d, i] = b.dataset.del.split("|"); await api(`${base}/itinerary/${d}/items/${i}`, { method: "DELETE" }); route(); })));
  $$("[data-rename]").forEach((b) => (b.onclick = guard(async () => { const t = prompt("이 날의 제목 (예: 도착 & 시내 구경)", days.find((d) => d.day === +b.dataset.rename).title); if (t !== null) { await api(`${base}/itinerary/${b.dataset.rename}`, { method: "PUT", body: { title: t } }); route(); } })));
  $$("[data-delplace]").forEach((b) => (b.onclick = guard(async () => { await api(`${base}/destinations/${b.dataset.delplace}`, { method: "DELETE" }); route(); })));
  $$("[data-delnote]").forEach((b) => (b.onclick = guard(async () => { await api(`${base}/notes/${b.dataset.delnote}`, { method: "DELETE" }); route(); })));
  $("#add-place").onclick = placeModal;
  $("#note-add").onclick = guard(async () => {
    const raw = $("#note-in").value.trim(); if (!raw) return;
    const tags = [...raw.matchAll(/#(\S+)/g)].map((x) => x[1]);
    await api(`${base}/notes`, { method: "POST", body: { content: raw.replace(/#\S+/g, "").trim() || raw, tags } }); route();
  });
}
function itemModal(day, it = null) {
  const m = modal(`<h2>${it ? "일정 수정" : `Day ${day} 일정 추가`}</h2>
    <div class="row"><div style="flex:.4"><label class="f">시간</label><input class="input" type="time" id="i-time" value="${esc(it?.time || "10:00")}" /></div>
      <div><label class="f">장소 / 활동</label><input class="input" id="i-place" value="${esc(it?.place || "")}" /></div></div>
    <label class="f">종류</label><select class="input" id="i-cat">${ITEM_CATS.map((c) => `<option ${c === it?.category ? "selected" : ""}>${c}</option>`).join("")}</select>
    <label class="f">메모</label><input class="input" id="i-memo" value="${esc(it?.memo || "")}" />
    <label class="f">예약 정보 <span class="faint">(선택 · 예약처 / 예약번호)</span></label>
    <div class="row"><input class="input" id="i-prov" placeholder="Klook" value="${esc(it?.reservation?.provider || "")}" /><input class="input" id="i-code" placeholder="KL-1234" value="${esc(it?.reservation?.code || "")}" /></div>
    <div class="err" id="i-err"></div><div class="actions"><button class="btn" data-close>취소</button><button class="btn primary" id="i-save">저장</button></div>`);
  $("#i-save", m).onclick = async () => {
    const prov = $("#i-prov", m).value.trim(), code = $("#i-code", m).value.trim();
    const body = { time: $("#i-time", m).value, place: $("#i-place", m).value, category: $("#i-cat", m).value,
      memo: $("#i-memo", m).value || null, done: it?.done || false, reservation: prov || code ? { provider: prov, code } : null };
    const url = `/api/trips/${S.trip.trip_id}/itinerary/${day}/items` + (it ? `/${it.item_id}` : "");
    try { await api(url, { method: it ? "PUT" : "POST", body }); close(); route(); } catch (e) { $("#i-err", m).textContent = e.message; }
  };
}
function placeModal() {
  const m = modal(`<h2>장소 저장</h2><div class="muted">장소마다 다른 정보(영업시간, 메뉴, 입장료…)를 자유롭게 저장할 수 있어요.</div>
    <div class="row"><div><label class="f">이름</label><input class="input" id="p-name" /></div>
      <div style="flex:.6"><label class="f">종류</label><select class="input" id="p-type"><option>관광지</option><option>맛집</option><option>쇼핑</option><option>카페</option><option>숙소</option></select></div></div>
    <label class="f">주소</label><input class="input" id="p-addr" />
    <label class="f">태그 <span class="faint">(쉼표로 구분)</span></label><input class="input" id="p-tags" placeholder="야경, 필수" />
    <label class="f">추가 정보 <span class="faint">(한 줄에 하나씩 "항목: 내용")</span></label><textarea class="input" id="p-extra" rows="3" placeholder="영업시간: 10:00-22:00&#10;대표메뉴: 완탕면"></textarea>
    <label style="display:flex;gap:8px;margin-top:12px;font-size:14px"><input type="checkbox" id="p-must" /> 꼭 가야 하는 곳 ⭐</label>
    <div class="err" id="p-err"></div><div class="actions"><button class="btn" data-close>취소</button><button class="btn primary" id="p-save">저장</button></div>`);
  $("#p-save", m).onclick = async () => {
    const extra = {}; $("#p-extra", m).value.split("\n").forEach((l) => { const i = l.indexOf(":"); if (i > 0) extra[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
    try { await api(`/api/trips/${S.trip.trip_id}/destinations`, { method: "POST", body: { name: $("#p-name", m).value, type: $("#p-type", m).value,
        address: $("#p-addr", m).value || null, tags: $("#p-tags", m).value.split(",").map((s) => s.trim()).filter(Boolean), must_visit: $("#p-must", m).checked, extra } });
      close(); route(); } catch (e) { $("#p-err", m).textContent = e.message; }
  };
}

// ================================================================= Expenses
async function pageExpenses(v) {
  const id = S.trip.trip_id, cur = S.trip.base_currency;
  const list = await api(`/api/trips/${id}/expenses` + (S.expFilter ? `?category_id=${S.expFilter}` : ""));
  const total = list.reduce((s, e) => s + e.amount_base, 0);
  const SPLIT = { shares: "배수", equal: "균등", amount: "금액", ratio: "비율" };
  v.innerHTML = head("경비", tripSub(), `<button class="btn primary" id="add-exp">+ 경비 추가</button>`) +
    `<div class="toolbar"><button class="filter-chip ${!S.expFilter ? "on" : ""}" data-f="">전체</button>
      ${S.categories.map((c) => `<button class="filter-chip ${S.expFilter === c.category_id ? "on" : ""}" data-f="${c.category_id}">${icon(c.icon, 15)} ${esc(c.name)}</button>`).join("")}
      <span style="margin-left:auto" class="muted">${list.length}건 · 합계 <b style="color:var(--ink)" class="num">${money(total)}</b></span></div>
    ${list.length ? `<table class="t"><thead><tr><th>날짜</th><th>내용</th><th>카테고리</th><th>결제자</th><th>분할</th><th class="r">결제 금액</th><th class="r">${cur} 환산</th></tr></thead><tbody>
      ${list.map((e) => `<tr class="click" data-id="${e.expense_id}">
        <td class="muted num">${fmtDate(e.spent_at)}</td>
        <td><b>${esc(e.title)}</b> ${e.has_receipt ? `<span class="chip y">${icon("receipt", 13)} 영수증</span>` : ""}<div class="faint" style="font-size:12px">${esc(e.split_names || "")}</div></td>
        <td><span class="cat-chip">${catBadge(e.icon, e.color, 28)}${esc(e.category)}</span></td>
        <td>${esc(e.paid_by_name)}</td><td><span class="chip">${SPLIT[e.split_type]} · ${e.split_count}명</span></td>
        <td class="r num">${money(e.amount, e.currency)}</td><td class="r num"><b>${money(e.amount_base)}</b></td></tr>`).join("")}</tbody></table>`
      : `<div class="empty">경비가 없어요. 오른쪽 위 <b>+ 경비 추가</b>로 기록해 보세요.</div>`}`;
  $("#add-exp").onclick = () => expenseModal();
  $$("[data-f]").forEach((b) => (b.onclick = () => { S.expFilter = b.dataset.f ? +b.dataset.f : null; route(); }));
  $$("tr[data-id]").forEach((r) => (r.onclick = () => expenseDetail(+r.dataset.id)));
}

// 설명에 들어간 단어로 카테고리를 자동 추천 (Splitser 처럼 아이콘이 알아서 바뀜, 직접 고르면 그 선택 유지)
const CAT_WORDS = [
  ["항공", /항공|비행기|airline|flight|에어|대한항공|아시아나|제주항공|진에어|티웨이|cathay|ke\d|oz\d/i],
  ["숙소", /호텔|숙소|게스트하우스|에어비앤비|airbnb|hotel|hostel|료칸|리조트|민박|박\b|\d박/i],
  ["카페·간식", /카페|커피|coffee|cafe|밀크티|디저트|에그타르트|빵|베이커리|아이스크림|간식|버블티|551/i],
  ["식비", /식당|점심|저녁|아침|브런치|라멘|스시|초밥|딤섬|훠궈|고기|맛집|이자카야|오마카세|밥|타코야키|오코노미야키|샤오룽바오|레스토랑|food|dinner|lunch/i],
  ["교통", /택시|지하철|버스|기차|철도|mtr|jr|페리|교통|스이카|옥토퍼스|공항철도|익스프레스|렌터카|주유|디디|uber|grab|train|metro|bus/i],
  ["쇼핑", /쇼핑|기념품|면세|굿즈|선물|돈키호테|마켓|아울렛|shopping|souvenir/i],
  ["관광", /입장|티켓|투어|관광|박물관|전망대|디즈니|유니버설|usj|테마파크|스카이|트램|패스|ticket|tour/i],
];
const guessCategory = (text) => {
  for (const [name, re] of CAT_WORDS) if (re.test(text)) return S.categories.find((c) => c.name === name);
  return null;
};
const fmtRate = (v) => (v >= 100 ? v.toFixed(2) : v >= 1 ? v.toFixed(4) : v.toPrecision(4));
const fmtNum = (v, cur) => Number(v || 0).toLocaleString("ko-KR", { maximumFractionDigits: NODEC.includes(cur) ? 0 : 2 });

// ================================================================= 경비 입력 (Splitser 화면 구성)
async function expenseModal(exp = null) {
  try { S.rates = await api("/api/exchange-rates"); } catch { /* 저장된 목록 그대로 */ }
  const members = S.trip.members, base = S.trip.base_currency;
  // Splitser 처럼 마지막에 쓴 통화를 기억 (처음엔 원화)
  const startCur = exp?.currency || localStorage.getItem("ts_cur") || "KRW";
  const st = {
    kind: "expense", mode: "shares",
    cat: exp?.category_id || null, catTouched: !!exp,
    weights: {}, fixed: {},
  };
  // 기존 경비 불러오기: 어떤 분할 방식이든 배수 / 고정 금액으로 바꿔서 보여준다
  if (exp) {
    for (const s of exp.splits) {
      if (exp.split_type === "shares") {
        if (s.fixed_amount) st.fixed[s.user_id] = +s.fixed_amount;
        if (s.ratio) st.weights[s.user_id] = +s.ratio;
      } else if (exp.split_type === "ratio") st.weights[s.user_id] = +s.ratio;
      else if (exp.split_type === "amount") st.fixed[s.user_id] = +(s.share_amount / exp.exchange_rate).toFixed(2);
      else st.weights[s.user_id] = 1;
    }
    if (Object.keys(st.fixed).length && !Object.keys(st.weights).length) st.mode = "amounts";
  }
  const opts = (sel) => members.map((u) => `<option value="${u.user_id}" ${u.user_id === sel ? "selected" : ""}>${esc(u.name)}${u.user_id === S.user.user_id ? " (나)" : ""}</option>`).join("");
  const m = modal(`
    <div class="sx-top"><button class="sx-round" data-close title="닫기">✕</button><b id="x-head">${exp ? "지출 수정" : "새 지출"}</b>
      <button class="sx-round ok" id="x-save" title="저장">✓</button></div>
    <div class="seg sx-kind" id="x-kind"><button data-k="expense">지출</button><button data-k="transfer">송금</button></div>

    <div class="sx-line">
      <div class="sx-box grow"><input id="x-title" placeholder="설명 (예: 이치란 라멘)" value="${esc(exp?.title || "")}" />
        <button class="sx-catbtn" id="x-catbtn" title="카테고리 바꾸기"></button></div>
    </div>
    <div id="x-catrow" class="sx-cats hidden">${S.categories.map((c) => `<button data-c="${c.category_id}">${catBadge(c.icon, c.color, 26)}<span>${esc(c.name)}</span></button>`).join("")}</div>

    <div class="sx-line">
      <div class="sx-box grow sx-amtfield"><span class="sx-sym" id="x-sym"></span>
        <input id="x-amt" class="num" type="number" step="0.01" min="0" inputmode="decimal" placeholder="0" value="${exp?.amount ?? ""}" /></div>
      <select id="x-cur" class="sx-box sx-curbtn" title="결제 통화">${S.rates.map((r) => `<option value="${r.currency}" ${r.currency === startCur ? "selected" : ""}>${r.currency}</option>`).join("")}</select>
    </div>
    <div class="sx-curs">${[...new Set(["KRW", base, "USD"])].map((c) => `<button data-cur="${c}">${SYM[c] || ""} ${c}${c === base ? " · 기준" : ""}</button>`).join("")}</div>
    <div class="sx-live" id="x-live"></div>

    <div class="sx-label" id="x-payer-label">결제한 사람</div>
    <div class="sx-line">
      <div class="sx-box grow sx-pick"><span class="avatar sm" id="x-payer-av"></span><select id="x-payer">${opts(exp?.paid_by || S.user.user_id)}</select><span class="sx-chev">⌃⌄</span></div>
      <input type="date" class="sx-box sx-date" id="x-date" min="${S.trip.start_date}" max="${S.trip.end_date}" value="${exp?.spent_at || S.trip.start_date}" />
    </div>
    <div id="x-to-sec" class="hidden">
      <div class="sx-label">받은 사람</div>
      <div class="sx-line"><div class="sx-box grow sx-pick"><span class="avatar sm" id="x-to-av"></span><select id="x-to">${opts(members.find((u) => u.user_id !== S.user.user_id)?.user_id)}</select><span class="sx-chev">⌃⌄</span></div></div>
    </div>

    <div id="x-for-sec">
      <div class="sx-label">분할</div>
      <div class="sx-line">
        <div class="sx-box grow sx-pick">${icon("pie", 18)}<select id="x-mode"><option value="shares">배수 (1x · 2x …)</option><option value="amounts">금액 직접 입력</option></select><span class="sx-chev">⌃⌄</span></div>
        <button class="sx-box sx-iconbtn" id="x-all"></button>
        <button class="sx-box sx-eq" id="x-eq">균등 분할</button>
      </div>
      <div id="x-for" class="sx-members"></div>
      <div class="sx-sum" id="x-sum"></div>
    </div>

    <div class="sx-label">메모</div>
    <input class="sx-box sx-memo" id="x-memo" value="${esc(exp?.memo || "")}" placeholder="선택" />
    <div class="err" id="x-err"></div>
    ${exp ? `<div class="actions"><button class="btn danger" id="x-del">이 지출 삭제</button></div>` : ""}`, "wide sx");

  const cur = () => $("#x-cur", m).value;
  const amt = () => +$("#x-amt", m).value || 0;
  const payer = () => +$("#x-payer", m).value;
  const rateOf = (c) => +(S.rates.find((r) => r.currency === c)?.rate_to_krw || 1);
  const nameOf = (id) => members.find((u) => u.user_id === id)?.name || "";

  const paintTop = () => {
    const tr = st.kind === "transfer";
    $$("#x-kind button", m).forEach((b) => b.classList.toggle("on", b.dataset.k === st.kind));
    $("#x-head", m).textContent = exp ? "지출 수정" : tr ? "새 송금" : "새 지출";
    $("#x-for-sec", m).classList.toggle("hidden", tr);
    $("#x-to-sec", m).classList.toggle("hidden", !tr);
    $("#x-payer-label", m).textContent = tr ? "보낸 사람" : "결제한 사람";
    $("#x-catbtn", m).classList.toggle("hidden", tr);
    if (tr) $("#x-catrow", m).classList.add("hidden");
    $("#x-title", m).placeholder = tr ? "설명 (예: 숙소비 보냄)" : "설명 (예: 이치란 라멘)";
    const c = S.categories.find((x) => x.category_id === st.cat);
    $("#x-catbtn", m).innerHTML = catBadge(c ? c.icon : "receipt", c ? c.color : "#8a8f98", 34);
    $$("#x-catrow button", m).forEach((b) => b.classList.toggle("on", +b.dataset.c === st.cat));
    $("#x-payer-av", m).textContent = initials(nameOf(payer()));
    $("#x-to-av", m).textContent = initials(nameOf(+$("#x-to", m).value));
    $("#x-mode", m).value = st.mode;
  };
  // 입력하는 즉시 기준 통화(HKD)와 USD 로 환산해서 보여준다 (서버 왕복 없이)
  const paintLive = () => {
    const c = cur(), a = amt();
    $("#x-sym", m).textContent = SYM[c] || c;
    $$("[data-cur]", m).forEach((b) => b.classList.toggle("on", b.dataset.cur === c));
    const targets = [...new Set([base, "USD", "KRW"])].filter((t) => t !== c);
    const conv = (t) => (a * rateOf(c)) / rateOf(t);
    const r0 = S.rates.find((r) => r.currency === c) || {};
    const live = S.rates.some((r) => r.source === "ExchangeRate-API");
    const when = r0.updated_at ? new Date(r0.updated_at).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
    $("#x-live", m).innerHTML = `<div class="sx-live-vals">${targets.map((t) => `<span><small>${t}${t === base ? " · 기준" : ""}</small><b class="num">≈ ${money(conv(t), t)}</b></span>`).join("")}</div>
      <div class="sx-live-src">1 ${c} = ${fmtRate(rateOf(c) / rateOf(base))} ${base} · ${fmtRate(rateOf(c) / rateOf("USD"))} USD ·
        ${live ? `실시간 환율 (${when} 갱신)` : "저장된 환율 (인터넷 연결 시 실시간으로 바뀜)"} · <a href="https://www.exchangerate-api.com" target="_blank" rel="noopener">Rates By Exchange Rate API</a></div>`;
  };
  // 동행자 한 줄씩: 이름 | 배수 | 금액 (Splitser 와 같은 배치)
  const paintFor = (orig = {}, baseShares = {}) => {
    const amounts = st.mode === "amounts";
    $("#x-for", m).classList.toggle("amounts", amounts);
    $("#x-for", m).innerHTML = members.map((u) => {
      const id = u.user_id, w = st.weights[id] || 0, f = st.fixed[id];
      const on = w > 0 || f != null, share = orig[id], bshare = baseShares[id];
      return `<div class="sx-mrow ${on ? "on" : ""}">
        <span class="sx-name">${esc(u.name)}${id === payer() ? ' <span class="chip y">결제</span>' : ""}</span>
        <button class="sx-minus" data-minus="${id}" title="${f != null ? "고정 금액 빼기" : "−1x"}" aria-label="${esc(u.name)} ${f != null ? "고정 금액 빼기" : "1x 줄이기"}" ${on ? "" : "disabled"}>−</button>
        <button class="sx-x num" data-x="${id}" title="누르면 +1x" aria-label="${esc(u.name)} 1x 늘리기">${f != null ? "고정" : `${w}x`}</button>
        <label class="sx-mamt"><span>${SYM[cur()] || cur()}</span>
          <input class="num" data-fix="${id}" type="number" step="0.01" min="0" value="${f ?? ""}" placeholder="${fmtNum(share || 0, cur())}" /></label>
        ${cur() !== base ? `<small class="sx-mbase num">${bshare != null ? money(bshare, base) : ""}</small>` : ""}
      </div>`;
    }).join("");
    $$("[data-x]", m).forEach((b) => {
      const id = +b.dataset.x;
      b.onclick = (e) => { delete st.fixed[id]; st.weights[id] = Math.max(0, (st.weights[id] || 0) + (e.shiftKey ? -1 : 1)); if (!st.weights[id]) delete st.weights[id]; refresh(); };
      b.oncontextmenu = (e) => { e.preventDefault(); delete st.fixed[id]; st.weights[id] = Math.max(0, (st.weights[id] || 0) - 1); if (!st.weights[id]) delete st.weights[id]; refresh(); };
    });
    // − 버튼: 고정 금액이면 고정을 풀고, 배수면 1x 줄인다 (0x 가 되면 분할에서 빠짐)
    $$("[data-minus]", m).forEach((b) => (b.onclick = () => {
      const id = +b.dataset.minus;
      if (st.fixed[id] != null) delete st.fixed[id];
      else { st.weights[id] = Math.max(0, (st.weights[id] || 0) - 1); if (!st.weights[id]) delete st.weights[id]; }
      refresh();
    }));
    // 모두 빼기 / 모두 포함: 지금 상태에 맞는 글자로 보여준다
    const any = Object.keys(st.weights).length || Object.keys(st.fixed).length;
    $("#x-all", m).innerHTML = `${icon("users", 18)}<span>${any ? "모두 빼기" : "모두 포함"}</span>`;
    $("#x-all", m).title = any ? "모든 사람을 분할에서 빼기 (0x)" : "모든 사람을 1x 로 포함";
    $$("[data-fix]", m).forEach((i) => (i.onchange = () => { const id = +i.dataset.fix;
      if (i.value === "" || +i.value === 0) delete st.fixed[id]; else { st.fixed[id] = +i.value; delete st.weights[id]; } refresh(); }));
  };
  const body = () => ({
    title: $("#x-title", m).value.trim() || (S.categories.find((c) => c.category_id === st.cat)?.name ?? "경비"),
    category_id: st.cat || S.categories.find((c) => c.name === "기타").category_id,
    amount: amt(), currency: cur(), paid_by: payer(), split_type: "shares",
    spent_at: $("#x-date", m).value, memo: $("#x-memo", m).value || null,
    values: Object.fromEntries(Object.entries(st.weights).filter(([, w]) => w > 0)),
    fixed: Object.fromEntries(Object.entries(st.fixed).filter(([, v]) => v > 0)),
  });
  let tmr;
  function refresh() {
    paintTop(); paintLive(); paintFor();
    clearTimeout(tmr);
    tmr = setTimeout(async () => {
      $("#x-err", m).textContent = ""; $("#x-sum", m).textContent = "";
      if (!amt() || st.kind === "transfer") return;
      const b = body();
      if (!Object.keys(b.values).length && !Object.keys(b.fixed).length) {
        $("#x-sum", m).textContent = "누가 나눠 낼지 정하세요 — 균등 분할을 누르거나 배수 칸을 눌러 1x, 2x …"; return;
      }
      try {
        const r = await api(`/api/trips/${S.trip.trip_id}/expenses/preview`, { method: "POST", body: b });
        paintFor(r.shares_orig || {}, r.shares);
        const fsum = Object.values(b.fixed).reduce((s, v) => s + v, 0);
        $("#x-sum", m).textContent = `${Object.keys(r.shares).length}명이 나눠요 · 합계 ${money(amt(), cur())}${fsum ? ` (고정 ${money(fsum, cur())})` : ""} · 저장될 금액 ${money(r.amount_base, base)}`;
      } catch (e) { $("#x-err", m).textContent = e.message; }
    }, 200);
  }

  $$("#x-kind button", m).forEach((b) => (b.onclick = () => { st.kind = b.dataset.k; refresh(); }));
  $("#x-catbtn", m).onclick = () => $("#x-catrow", m).classList.toggle("hidden");
  $$("#x-catrow button", m).forEach((b) => (b.onclick = () => { st.cat = +b.dataset.c; st.catTouched = true; $("#x-catrow", m).classList.add("hidden"); paintTop(); }));
  $("#x-title", m).oninput = () => { if (!st.catTouched) { const g = guessCategory($("#x-title", m).value); if (g) { st.cat = g.category_id; paintTop(); } } };
  ["#x-amt", "#x-cur", "#x-payer", "#x-to"].forEach((s) => ($(s, m).oninput = refresh));
  $$("[data-cur]", m).forEach((b) => (b.onclick = () => { $("#x-cur", m).value = b.dataset.cur; refresh(); }));
  $("#x-mode", m).onchange = () => { st.mode = $("#x-mode", m).value; refresh(); };
  // 균등 분할: 모두 1x (고정 금액은 지움)
  $("#x-eq", m).onclick = () => { st.fixed = {}; st.mode = "shares"; members.forEach((u) => (st.weights[u.user_id] = 1)); refresh(); };
  // 모두 빼기 / 모두 포함: 한 명이라도 포함돼 있으면 모두 빼기, 아무도 없으면 모두 1x
  $("#x-all", m).onclick = () => {
    const any = Object.keys(st.weights).length || Object.keys(st.fixed).length;
    st.fixed = {}; st.weights = {};
    if (!any) members.forEach((u) => (st.weights[u.user_id] = 1));
    refresh();
  };
  $("#x-save", m).onclick = async () => {
    try {
      if (!amt()) throw new Error("금액을 입력하세요.");
      localStorage.setItem("ts_cur", cur());
      if (st.kind === "transfer") {
        const to = +$("#x-to", m).value;
        if (to === payer()) throw new Error("보낸 사람과 받은 사람이 같아요.");
        await api(`/api/trips/${S.trip.trip_id}/transfers`, { method: "POST", body: { from_user: payer(), to_user: to, amount: amt(), currency: cur() } });
        close(); toast("송금을 정산 완료로 기록했어요 ✅"); return route();
      }
      const url = exp ? `/api/expenses/${exp.expense_id}` : `/api/trips/${S.trip.trip_id}/expenses`;
      await api(url, { method: exp ? "PUT" : "POST", body: body() }); close(); toast(exp ? "지출을 수정했어요" : "지출을 기록했어요"); route();
    } catch (e) { $("#x-err", m).textContent = e.message; }
  };
  if (exp) $("#x-del", m).onclick = guard(async () => { if (!confirm("이 지출을 삭제할까요?")) return; await api(`/api/expenses/${exp.expense_id}`, { method: "DELETE" }); close(); toast("삭제했어요"); route(); });
  if (exp) $("#x-kind", m).classList.add("hidden");
  refresh();
  setTimeout(() => (exp ? null : $("#x-title", m).focus()), 50);
}

const rateOfCur = (c) => +(S.rates.find((r) => r.currency === c)?.rate_to_krw || 1);
async function expenseDetail(eid) {
  const e = await api(`/api/expenses/${eid}`);
  const cur = e.base_currency, r = e.receipt;
  const SPLIT = { shares: "배수 · 고정 금액", equal: "균등 분할", amount: "금액 지정", ratio: "비율 지정" };
  const m = modal(`<div class="row" style="align-items:flex-start"><div><span class="cat-chip">${catBadge(e.icon, e.color, 30)}${esc(e.category)}</span><h2 style="margin-top:8px">${esc(e.title)}</h2>
      <div class="muted">${fmtDate(e.spent_at)} · ${esc(e.paid_by_name)} 결제 · ${SPLIT[e.split_type]}</div></div>
      <div style="flex:none;text-align:right"><div style="font-size:26px;font-weight:800" class="num">${money(e.amount_base, cur)}</div>
      ${e.currency !== cur ? `<div class="faint num">${money(e.amount, e.currency)} × ${(+e.exchange_rate).toFixed(6)}</div>` : ""}
      ${cur !== "USD" ? `<div class="faint num">≈ ${money(e.amount_base * rateOfCur(cur) / rateOfCur("USD"), "USD")} (현재 환율)</div>` : ""}</div></div>
    ${e.memo ? `<div class="note" style="margin-top:14px">${esc(e.memo)}</div>` : ""}
    <h3 style="margin:20px 0 6px;font-size:15px">분담 내역 <span class="faint" style="font-weight:500;font-size:12px">PostgreSQL · expense_splits</span></h3>
    ${e.splits.map((s) => `<div class="list-row"><div class="avatar sm">${esc(initials(s.name))}</div><div class="grow"><div class="t">${esc(s.name)}</div>
      ${s.fixed_amount ? `<div class="m">고정 ${money(s.fixed_amount, e.currency)}</div>` : s.ratio ? `<div class="m">${+s.ratio}x</div>` : ""}</div><div class="amt num">${money(s.share_amount, cur)}</div></div>`).join("")}
    <h3 style="margin:22px 0 6px;font-size:15px;display:flex;justify-content:space-between">영수증 <span class="faint" style="font-weight:500;font-size:12px">MongoDB · receipts</span></h3>
    <div id="rc"></div>
    <div class="actions"><button class="btn" data-close>닫기</button><button class="btn dark" id="d-edit">경비 수정</button></div>`, "wide");
  const rc = $("#rc", m);
  const showReceipt = () => {
    rc.innerHTML = r ? `<div class="card box">${r.store ? `<b>${esc(r.store)}</b>` : ""}
        ${r.items?.length ? `<table class="t receipt-items" style="margin-top:6px"><tbody>${r.items.map((i) => `<tr><td>${esc(i.name)}</td><td class="r faint">× ${i.qty}</td><td class="r num">${money(i.qty * i.price, e.currency)}</td></tr>`).join("")}
          <tr><td><b>합계</b></td><td></td><td class="r num"><b>${money(r.items_total, e.currency)}</b></td></tr></tbody></table>` : ""}
        ${r.image ? `<img class="receipt-img" src="${r.image}" alt="영수증" />` : ""}${r.note ? `<div class="faint" style="font-size:13px;margin-top:6px">${esc(r.note)}</div>` : ""}
        <div style="margin-top:10px" class="row"><button class="btn sm" id="r-edit" style="flex:none">수정</button><button class="btn sm danger" id="r-del" style="flex:none">삭제</button></div></div>`
      : `<div class="card box"><div class="faint" style="font-size:14px">등록된 영수증이 없어요.</div><button class="btn sm soft" style="margin-top:10px" id="r-edit">+ 영수증 등록</button></div>`;
    $("#r-edit", m).onclick = () => receiptForm();
    if (r) $("#r-del", m).onclick = guard(async () => { await api(`/api/expenses/${eid}/receipt`, { method: "DELETE" }); close(); expenseDetail(eid); route(); });
  };
  const receiptForm = () => {
    const items = r?.items?.length ? r.items : [{ name: "", qty: 1, price: "" }];
    rc.innerHTML = `<div class="card box"><label class="f" style="margin-top:0">상호</label><input class="input" id="r-store" value="${esc(r?.store || "")}" />
      <label class="f">구매 항목 <span class="faint">(${e.currency})</span></label><div id="r-items"></div><button class="btn ghost sm" id="r-add">+ 항목</button>
      <label class="f">영수증 사진 <span class="faint">(선택 · 2MB 이하)</span></label><input type="file" accept="image/*" id="r-img" />
      <label class="f">메모</label><input class="input" id="r-note" value="${esc(r?.note || "")}" />
      <div class="err" id="r-err"></div><button class="btn primary sm" id="r-save">영수증 저장</button></div>`;
    const addRow = (i = { name: "", qty: 1, price: "" }) => $("#r-items", m).insertAdjacentHTML("beforeend",
      `<div class="row ri" style="margin-bottom:6px"><input class="input r-n" placeholder="항목" value="${esc(i.name)}" /><input class="input r-q num" type="number" style="flex:.3" value="${i.qty}" /><input class="input r-p num" type="number" step="0.01" style="flex:.5" placeholder="단가" value="${i.price}" /></div>`);
    items.forEach(addRow); $("#r-add", m).onclick = () => addRow();
    $("#r-save", m).onclick = async () => {
      try {
        const f = $("#r-img", m).files[0];
        const image = f ? await new Promise((ok, no) => { if (f.size > 2e6) return no(new Error("이미지는 2MB 이하만 가능해요")); const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.readAsDataURL(f); }) : undefined;
        const its = $$(".ri", m).map((x) => ({ name: $(".r-n", x).value.trim(), qty: +$(".r-q", x).value || 1, price: +$(".r-p", x).value || 0 })).filter((x) => x.name);
        await api(`/api/expenses/${eid}/receipt`, { method: "PUT", body: { store: $("#r-store", m).value || null, items: its, note: $("#r-note", m).value || null, image } });
        close(); toast("영수증을 저장했어요 🧾"); expenseDetail(eid); if (location.hash.endsWith("expenses")) route();
      } catch (err) { $("#r-err", m).textContent = err.message; }
    };
  };
  showReceipt();
  $("#d-edit", m).onclick = () => { close(); expenseModal(e); };
}

// ================================================================= Settlements
async function pageSettlements(v) {
  const id = S.trip.trip_id;
  const s = await api(`/api/trips/${id}/settlements`);
  const maxAbs = Math.max(1, ...s.balances.map((b) => Math.abs(b.balance)));
  const pending = s.history.filter((h) => h.status === "pending"), done = s.history.filter((h) => h.status === "completed");
  v.innerHTML = head("정산", tripSub(), s.all_settled ? "" : `<button class="btn primary" id="rec">정산 요청 기록하기</button>`) +
    `<div class="grid2">
      <div class="card"><h3>누가 누구에게 얼마를 보낼까?</h3>
        ${s.naive_count != null && s.naive_count > s.optimized_count ? `<div class="save-badge"><div class="big num"><s>${s.naive_count}회</s> → ${s.optimized_count}회</div>
          <div class="muted" style="font-size:13px;line-height:1.5">경비마다 결제자에게 따로 보내면 <b>${s.naive_count}번</b> 송금해야 하지만,<br>개인별 잔액을 합쳐 계산하면 <b>${s.optimized_count}번</b>이면 끝나요.</div></div>` : ""}
        ${s.transfers.length ? s.transfers.map((t) => `<div class="transfer"><div class="avatar">${esc(initials(t.from_name))}</div><b>${esc(t.from_name)}</b>
          <span class="arrow">→</span><div class="avatar">${esc(initials(t.to_name))}</div><b>${esc(t.to_name)}</b><span class="amt num">${money(t.amount)}</span></div>`).join("")
          : `<div class="note" style="text-align:center;padding:24px">🎉 모든 정산이 끝났어요!</div>`}
        <div class="faint" style="font-size:12px;margin-top:6px">정산 잔액 = 개인 결제액 − 개인 부담액 (+ 보낸 금액 − 받은 금액). 실제 송금은 하지 않고 정산 내역만 기록합니다.</div>
      </div>
      <div class="card"><h3>개인별 정산 잔액</h3>
        <div class="legend"><span><i class="dot" style="background:var(--pos)"></i>받을 돈</span><span><i class="dot" style="background:var(--neg)"></i>보낼 돈</span></div>
        ${s.balances.map((b) => { const w = (Math.abs(b.balance) / maxAbs) * 50;
          const tip = `<b>${esc(b.name)}</b><br>결제 ${money(b.paid)} · 부담 ${money(b.owed)}${b.sent || b.received ? `<br>보냄 ${money(b.sent)} · 받음 ${money(b.received)}` : ""}<br>잔액 ${money(b.balance, undefined, true)}`;
          return `<div class="bal-row" data-tip="${esc(tip)}"><div><b>${esc(b.name)}</b><div class="faint" style="font-size:12px">결제 ${money(b.paid)}<br>부담 ${money(b.owed)}</div></div>
            <div class="diverge"><div class="axis"></div>${b.balance ? `<div class="bar ${b.balance > 0 ? "pos" : "neg"}" style="width:${w}%"></div>` : ""}</div>
            <div class="num" style="text-align:right;font-weight:800">${b.balance === 0 ? '<span class="chip g">완료</span>' : money(b.balance, undefined, true)}</div></div>`; }).join("")}
      </div></div>
    <div class="grid2e" style="margin-top:28px">
      <div class="card"><h3>정산 대기 <span class="chip y">${pending.length}건</span></h3>
        ${pending.map((h) => `<div class="list-row"><div class="grow"><div class="t">${esc(h.from_name)} → ${esc(h.to_name)}</div><div class="m">요청 ${new Date(h.created_at).toLocaleString("ko-KR")}</div></div>
          <div class="amt num">${money(h.amount)}</div><button class="btn sm primary" style="flex:none" data-done="${h.settlement_id}">송금 완료</button>
          <button class="icon-btn" data-delst="${h.settlement_id}">✕</button></div>`).join("") || `<div class="empty">대기 중인 정산이 없어요</div>`}</div>
      <div class="card"><h3>완료된 정산 <span class="chip g">${done.length}건</span></h3>
        ${done.map((h) => `<div class="list-row"><div class="grow"><div class="t">${esc(h.from_name)} → ${esc(h.to_name)}</div><div class="m">완료 ${new Date(h.completed_at).toLocaleString("ko-KR")}</div></div>
          <div class="amt num">${money(h.amount)}</div><button class="icon-btn" data-delst="${h.settlement_id}" title="기록 삭제">✕</button></div>`).join("") || `<div class="empty">아직 없어요</div>`}</div>
    </div>`;
  if ($("#rec")) $("#rec").onclick = guard(async () => { const r = await api(`/api/trips/${id}/settlements/record`, { method: "POST" }); toast(`${r.recorded}건의 정산 요청을 기록했어요`); route(); });
  $$("[data-done]").forEach((b) => (b.onclick = guard(async () => { await api(`/api/settlements/${b.dataset.done}/complete`, { method: "PATCH" }); toast("송금 완료로 표시했어요 ✅"); route(); })));
  $$("[data-delst]").forEach((b) => (b.onclick = guard(async () => { await api(`/api/settlements/${b.dataset.delst}`, { method: "DELETE" }); route(); })));
}

// ================================================================= Analytics
async function pageAnalytics(v) {
  const a = await api(`/api/trips/${S.trip.trip_id}/analytics`);
  v.innerHTML = head("지출 분석", tripSub()) +
    `<div class="kpis">
      <div class="kpi"><small>총 지출</small><div class="v num">${money(a.total)}</div><div class="s">예산 ${money(a.budget)}</div></div>
      <div class="kpi"><small>하루 평균</small><div class="v num">${money(a.per_day)}</div><div class="s">${a.by_day.length}일 기준</div></div>
      <div class="kpi"><small>1인 1일 평균</small><div class="v num">${money(a.per_person_per_day)}</div><div class="s">${a.by_member.length}명 기준</div></div>
      <div class="kpi y"><small>가장 큰 지출 카테고리</small><div class="v" style="display:flex;align-items:center;gap:10px">${a.by_category[0] ? `${catBadge(a.by_category[0].icon, a.by_category[0].color, 36)}${esc(a.by_category[0].name)}` : "–"}</div><div class="s">${a.by_category[0] ? `전체의 ${a.by_category[0].pct}%` : ""}</div></div>
    </div>
    <div class="grid2e">
      <div class="card"><h3>날짜별 지출</h3>${columnChart(a.by_day)}</div>
      <div class="card"><h3>카테고리별 지출</h3>${catBars(a.by_category)}</div>
    </div>
    <div class="grid2e" style="margin-top:26px">
      <div class="card"><h3>동행자별 결제액 vs 부담액</h3>${memberChart(a.by_member)}</div>
      <div class="card"><h3>평균보다 큰 지출 <span class="faint" style="font-size:12px;font-weight:500">Subquery</span></h3>
        ${a.above_average.map((e) => `<div class="list-row"><div class="grow"><div class="t">${esc(e.title)}</div><div class="m">${esc(e.category)} · ${esc(e.paid_by_name)}</div></div><div class="amt num">${money(e.amount_base)}</div></div>`).join("") || `<div class="empty">–</div>`}
        <h3 style="margin-top:20px">통화별 결제</h3>
        <table class="t"><thead><tr><th>통화</th><th class="r">건수</th><th class="r">원래 금액</th><th class="r">${a.base_currency} 환산</th></tr></thead><tbody>
          ${a.by_currency.map((c) => `<tr><td><b>${c.currency}</b></td><td class="r">${c.cnt}</td><td class="r num">${money(c.original, c.currency)}</td><td class="r num">${money(c.converted)}</td></tr>`).join("")}</tbody></table>
      </div>
    </div>
    <div class="card" style="margin-top:26px"><h3>MongoDB Aggregation 분석 <span class="faint" style="font-size:12px;font-weight:500">$unwind · $group · $sort</span></h3>
      <div class="grid2e" style="grid-template-columns:1fr 1fr 1fr;gap:26px">
        <div><div class="muted" style="font-weight:700;font-size:13px;margin-bottom:6px">일정 종류별 개수</div>
          ${a.schedule_by_category.map((s) => `<div class="stat-line"><span>${esc(s.category)}</span><b>${s.count}개</b></div>`).join("") || `<div class="empty">–</div>`}</div>
        <div><div class="muted" style="font-weight:700;font-size:13px;margin-bottom:6px">영수증 속 가장 많이 쓴 항목</div>
          ${a.top_receipt_items.map((s) => `<div class="stat-line"><span>${esc(s.name)} <span class="faint">×${s.qty}</span></span><b class="num">${s.spent.toLocaleString()}</b></div>`).join("") || `<div class="empty">영수증이 없어요</div>`}</div>
        <div><div class="muted" style="font-weight:700;font-size:13px;margin-bottom:6px">저장한 장소 태그</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px">${a.place_tags.map((t) => `<span class="chip y">#${esc(t.tag)} ${t.count}</span>`).join("") || `<div class="empty">–</div>`}</div></div>
      </div></div>`;
}
function niceMax(v) { if (v <= 0) return 1; const p = 10 ** Math.floor(Math.log10(v)); return Math.ceil(v / p) * p; }
function columnChart(rows) {
  const W = 520, H = 220, L = 52, B = 28, T = 10, max = niceMax(Math.max(...rows.map((r) => r.total), 1));
  const bw = Math.min(46, ((W - L) / rows.length) * 0.55), step = (W - L) / rows.length;
  const y = (val) => T + (H - T - B) * (1 - val / max);
  const ticks = [0, 0.5, 1].map((f) => max * f);
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="날짜별 지출">
    ${ticks.map((tk) => `<line class="grid" x1="${L}" x2="${W}" y1="${y(tk)}" y2="${y(tk)}"/><text x="${L - 8}" y="${y(tk) + 4}" text-anchor="end">${money(tk).replace(/\.\d+$/, "")}</text>`).join("")}
    ${rows.map((r, i) => { const x = L + step * i + (step - bw) / 2, h = H - B - y(r.total);
      return `<g data-tip="<b>${fmtDate(r.day)}</b><br>${money(r.total)}"><rect class="hit" x="${L + step * i}" y="${T}" width="${step}" height="${H - T - B}"/>
        ${h > 0 ? `<path class="mark" fill="#257de0" d="M${x},${H - B} v${-(h - 4)} q0,-4 4,-4 h${bw - 8} q4,0 4,4 v${h - 4} z"/>` : ""}
        <text x="${x + bw / 2}" y="${H - 9}" text-anchor="middle">${fmtDate(r.day)}</text></g>`; }).join("")}
  </svg>`;
}
function memberChart(rows) {
  const max = niceMax(Math.max(1, ...rows.flatMap((r) => [r.paid, r.owed])));
  return `<div class="legend"><span><i class="dot" style="background:#257de0"></i>결제액</span><span><i class="dot" style="background:#f47230"></i>부담액</span></div>` +
    rows.map((r) => `<div class="cbar" data-tip="<b>${esc(r.name)}</b><br>결제 ${money(r.paid)}<br>부담 ${money(r.owed)}<br>잔액 ${money(r.paid - r.owed, undefined, true)}">
      <div class="top"><span><b>${esc(r.name)}</b></span><span class="num faint">${money(r.paid)} / ${money(r.owed)}</span></div>
      <div class="track" style="margin-bottom:4px"><div style="width:${(r.paid / max) * 100}%;background:#257de0"></div></div>
      <div class="track"><div style="width:${(r.owed / max) * 100}%;background:#f47230"></div></div></div>`).join("");
}

// ---------------------------------------------------------------- Modal helpers
function modal(html, cls = "") {
  const root = $("#modal-root");
  root.innerHTML = `<div class="overlay"><div class="modal ${cls}">${html}</div></div>`;
  const ov = $(".overlay", root);
  ov.onclick = (e) => { if (e.target === ov) close(); };
  $$("[data-close]", root).forEach((b) => (b.onclick = close));
  return $(".modal", root);
}
function close() { $("#modal-root").innerHTML = ""; }
document.addEventListener("keydown", (e) => e.key === "Escape" && close());

// TripSync invitations
const bell = document.createElement("button");
bell.className="nav ts-bell";
bell.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 10a7 7 0 0 1 14 0v4l2 4H3l2-4zM10 21h4"/></svg>알림 <b hidden></b>';
$("#nav").after(bell);
async function notices(open=false){
  const token=S.token, list=await api("/api/invitations");
  if(token!==S.token)return;
  const count=$("b",bell);
  count.hidden=!list.length; count.textContent=list.length;
  if(!open)return;
  const m=modal(`<h2>알림</h2><p class="muted">대기 중인 여행 초대 · ${list.length}</p>
    ${list.map(i=>i.locked?`<section class="ts-invite"><b>${esc(i.sender)}님의 여행 초대</b><p>아래에 전달받은 초대 코드를 입력하세요.</p></section>`:`<section class="ts-invite"><strong>${esc(i.sender)}님이 ${esc(i.title)} 여행에 초대했어요</strong>
    <p class="muted">${esc(i.start_date)} – ${esc(i.end_date)}</p>
    <div class="actions"><button class="btn" data-decline="${i.id}">거절</button>
    <button class="btn primary" data-accept="${i.id}">수락</button></div></section>`).join("") || '<p>새로운 초대가 없어요.</p>'}
    <details><summary>초대 코드 입력</summary><form class="row"><input class="input" aria-label="초대 코드" required placeholder="예: K7M2Q9"><button class="btn primary">확인</button></form></details>
    <div class="actions"><button class="btn" data-close>닫기</button></div>`);
  $("form",m).onsubmit=guard(async e=>{
    e.preventDefault();
    await api("/api/invitations/claim",{method:"POST",body:{code:$("input",m).value.trim()}});
    await notices(true); toast("초대가 확인됐어요. 수락을 누르면 여행에 참여해요.");
  });
  $$("[data-accept],[data-decline]",m).forEach(b=>b.onclick=guard(async()=>{
    const {accept,decline}=b.dataset;
    const r=await api("/api/invitations/"+(accept||decline)+"/"+(accept?"accept":"decline"),{method:"POST"});
    close(); await notices();
    if(accept){ location.hash="#/trip/"+r.trip_id+"/overview"; toast("여행에 참여했어요"); }
    else toast("초대를 거절했어요");
  }));
}
bell.onclick=guard(()=>notices(true));
function inviteResult(r){
  if(!r.code){toast(r.invited+"님에게 초대를 보냈어요.");return;}
  toast(r.invited+"님에게 가입 후 확인할 초대를 보냈어요.");
  const m=modal(`<h2>${esc(r.invited)}님 초대 대기 중</h2><p>아직 가입하지 않은 계정이에요. 상대방에게 아래 코드를 직접 공유해 주세요. 가입 후 알림에서 코드를 입력하면 여행을 확인할 수 있어요. 다시 초대하면 이전 코드는 만료돼요.</p>
    <input class="input" readonly aria-label="초대 코드" value="${esc(r.code)}"><div class="actions"><button class="btn" data-close>닫기</button><button class="btn primary" id="ts-copy">코드 복사</button></div>`);
  $("#ts-copy",m).onclick=guard(async()=>{ $("input",m).select(); await navigator.clipboard.writeText(r.code);toast("초대 코드를 복사했어요"); });
}
function drawFrame(el,img,f){
  const w=Math.max(el.clientWidth,el.clientHeight*img.naturalWidth/img.naturalHeight)*f.zoom;
  el.style.backgroundSize=w+"px auto";
  el.style.backgroundPosition=f.x+"% "+f.y+"%";
  el.style.backgroundRepeat="no-repeat";
}
function showTripCode(view,o){
  if (!o.invite_code) return;
  const id=o.trip.trip_id;
  const bar=document.createElement("span");
  bar.style.cssText="display:inline-flex;align-items:center;flex-wrap:wrap;gap:8px;background:#f5f6f8;padding:6px 10px;border-radius:10px;letter-spacing:0;font-weight:600;line-height:1.3;font-size:13px;color:#596273";
  bar.innerHTML=`<span>초대 코드</span><code style="color:#20232b;font:700 14px monospace;user-select:all"></code>
    <button class="btn sm" type="button" style="background:white;padding:5px 9px" aria-label="초대 코드 복사">복사</button>
    ${o.trip.my_role==="owner"?'<button type="button" class="icon-btn" aria-label="초대 코드 재발급" title="초대 코드 재발급" style="font-size:17px">↻</button>':""}`;
  const text=$("code",bar);
  const paint=code=>text.textContent=code;
  paint(o.invite_code);
  const add = $("#add-exp", view);
  const actions = add.parentElement;
  actions.style.cssText = "display:flex;align-items:center;justify-content:flex-end;gap:12px;flex-wrap:wrap;margin-left:auto;max-width:100%";
  bar.style.flex = add.style.flex = "0 0 auto";
  bar.style.maxWidth = "100%";
  add.before(bar);
  $(".page-head",view).style.flexWrap="wrap";
  $("button",bar).onclick=async()=>{
    try{await navigator.clipboard.writeText(text.textContent);toast("초대 코드를 복사했어요");}
    catch{const range=document.createRange();range.selectNodeContents(text);const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);toast("선택된 코드를 복사하세요");}
  };
  const reset=$(".icon-btn",bar);
  if(reset)reset.onclick=guard(async()=>{
    if(!confirm("새 코드를 발급할까요? 이전 코드와 그 코드로 만든 대기 초대가 만료돼요."))return;
    const result=await api("/api/trips/"+id+"/invite-code/rotate",{method:"POST"});
    paint(result.code);toast("새 초대 코드를 발급했어요");
  });
}

function setupFrame(cover){
  const hero=$(".trip-hero"), trip=S.trip;
  if(!cover)return;
  const img=new Image(), f=trip.frame||{x:50,y:40,zoom:1};
  img.onload=()=>{
    const paint=()=>drawFrame(hero,img,f);
    paint();
    const obs=new ResizeObserver(paint);obs.observe(hero);
    const btn=document.createElement("button");
    btn.className="btn sm";btn.textContent="사진 위치 조정";
    btn.onclick=guard(()=>editFrame(cover,f));
    $(".hero-act",hero).prepend(btn);
  };
  img.src=cover;
}
async function editFrame(image,initial={x:50,y:40,zoom:1}){
  const hero=$(".trip-hero"), id=S.trip.trip_id, img=new Image();
  img.src=image; await img.decode();
  const f={...initial};
  if(!hero.isConnected)return;
  const m=modal(`<h2>대표 사진 조정</h2><p class="muted">사진을 드래그하거나 아래 슬라이더로 조정하세요.</p>
    <div class="ts-frame"></div>
    ${[["zoom","확대"],["x","좌우"],["y","상하"]].map(([key,label])=>`<label>${label}<input type="range" data-k="${key}" min="${key==="zoom"?1:0}" max="${key==="zoom"?4:100}" step="0.01"></label>`).join("")}
    <div class="actions"><button class="btn" id="ts-reset" style="margin-right:auto">초기화</button><button class="btn" data-close>취소</button><button class="btn primary" id="ts-save">저장</button></div>`,"wide ts-editor");
  const box=$(".ts-frame",m),sliders=$$("input",m);
  box.style.backgroundImage='url("'+image+'")';
  const paint=()=>{
    box.style.aspectRatio=hero.clientWidth+" / "+(hero.classList.contains("nocover")?200:hero.clientHeight);
    drawFrame(box,img,f);sliders.forEach(s=>s.value=f[s.dataset.k]);
  };
  paint();
  const obs=new ResizeObserver(paint);obs.observe(hero);obs.observe(box);
  const cleanup=new MutationObserver(()=>{if(!m.isConnected){obs.disconnect();cleanup.disconnect();}});
  cleanup.observe($("#modal-root"),{childList:true});
  sliders.forEach(s=>s.oninput=()=>{f[s.dataset.k]=+s.value;paint();});
  let drag;
  box.onpointerdown=e=>{box.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,f.x,f.y];};
  box.onlostpointercapture=()=>drag=null;
  box.onpointermove=e=>{
    if(!drag || !box.hasPointerCapture(e.pointerId))return;
    const w=parseFloat(box.style.backgroundSize),h=w*img.naturalHeight/img.naturalWidth;
    const shift=(start,delta,space)=>space<0.01?start:Math.max(0,Math.min(100,start-100*delta/space));
    f.x=shift(drag[2],e.clientX-drag[0],w-box.clientWidth);
    f.y=shift(drag[3],e.clientY-drag[1],h-box.clientHeight);paint();
  };
  $("#ts-reset",m).onclick=()=>{Object.assign(f,{x:50,y:40,zoom:1});paint();};
  $("#ts-save",m).onclick=guard(async()=>{
    if(!hero.isConnected || S.trip?.trip_id!==id){close();return;}
    await api("/api/trips/"+id+"/cover",{method:"PUT",body:{image,...f}});
    close();await refreshTrip();await route();toast("대표 사진을 저장했어요");
  });
}
boot();