import { useActivity, Notices, Opportunities } from "./features/Activity";
import "./styles/experience.css";
import { clearDraft, readDraft, writeDraft, requestKey } from "./components/tabDraft";
import { displayStage } from "./components/fields";
import ShootingGuide from "./features/ShootingGuide";
import { Business } from "./features/Business";
import {Talent,RegisterTalent} from "./features/Freelance";
import Access,{MemberSetup} from "./features/Access";

import { Profile, StudioDetail } from "./features/Portfolio";
import StudioPage from "./features/StudioPage";
import { DemoButtons, AdminLogin } from "./features/Login";
import { api, ApiError, MAX_UPLOAD_BYTES, PORTFOLIO_BYTES, UnconfirmedSaveError } from "./api";
import RequestWizard from "./features/RequestWizard";
import ShootBoard from "./features/ShootBoard";
import Admin, { DemoChatViewer } from "./features/Admin";
import "./styles/workflows.css";
import Workspace, { nextJob } from "./features/Workspace";
import { useProjectChat } from "./features/ProjectChat";
import Project from "./features/Project";
import { StudioTools } from "./features/StudioTools";
import { useRef, useEffect, useState as state } from "react";
import { createRoot } from "react-dom/client";
import lens from "./components/lens.svg";
import BrandLogo from "./components/BrandLogo";
import { Bell, Search, Bookmark, X, Menu, MessageCircle, UserRound } from "lucide-react";
import "pretendard/dist/web/variable/pretendardvariable.css";
import "./styles/style.css";
import "./styles/business.css";
import "./styles/studio.css";
import "./styles/deliveries.css";
import Discover from "./features/Discover";
import BrandChatbot from "./features/BrandChatbot";
import { useMobileViewport } from "./components/useMobileViewport";
import "./styles/mobile.css";
import "./styles/board.css";

import { categories as cats } from "./components/Category";
import { groupFor } from "./components/FashionGroups";
import { Field } from "./components/fields";
/** 주소에서 화면 이름과 번호를 읽는다. 상품 페이지는 스튜디오와 상품 번호를 함께 쓴다. */
const here = () => {
  const [id = 0, item = 0] = location.hash.slice(1).split("-").map(Number);
  return { path: location.pathname.slice(1).replace(/\/$/, ""), id, item };
};
const visit = (path: string, id: number | string = 0, query = "") =>
  history.pushState({}, "", "/" + path + query + (id ? "#" + id : ""));
const labels = { brand: "브랜드", studio: "스튜디오", admin: "관리자", chat_viewer: "대화 열람자" };

function categoryFromLocation() {
  const category = new URLSearchParams(location.search).get("category");
  return location.pathname === "/explore" && category && groupFor(category) ? category : "전체";
}
const onlyNewFromLocation = () =>
  location.pathname === "/explore" && new URLSearchParams(location.search).get("filter") === "new";
const dashboards = ["brand", "studio"];
// Carry only a dashboard and numeric project ID through the email flow, never an arbitrary URL.
function dashboardBookmark() {
  const { path, id } = here();
  const target = dashboards.includes(path) ? path :
    ["login", "email"].includes(path) ? new URLSearchParams(location.search).get("dashboard") : null;
  if (!target || !dashboards.includes(target)) return null;
  return { target, id: Number.isSafeInteger(id) && id > 0 ? id : 0 };
}
function App() {
  useMobileViewport();
  const [wizardVersion, restartWizard] = state(0);
  const [data, set] = state<any>({ studios: [], jobs: [] }),
    [path, route] = state(here().path),
    [modal, show] = state(""),
    [pick, select] = state<any>(),
    [cat, filter] = state(categoryFromLocation),
    [onlyNew, setOnlyNew] = state(onlyNewFromLocation),
    [query, search] = state(""),
    [cut, pickCut] = state(""),
    [role, as] = state("brand"),
    [busy, wait] = state(false),
    [error, err] = state(""),
    [enlarged, enlarge] = state(false),
    [zoom, view] = state(""),
    [saved, save] = state<number[]>([]),
    [current, open] = state(here().id),
    [item, choose] = state(here().item),
    [expanded, expand] = state(false);
  const { user: u, studios, jobs, demo } = data,
    brand = u?.role == "brand",
    studio = u?.role == "studio",
    freelancer = u?.memberType==="freelancer",
    admin = u?.role == "admin";
  const memberIntent = useRef("");
  const requestedStudio = useRef<any>(null);
  // The registration handoff carries only the current tab’s text fields.
  const guestDraft = useRef<any>(null);
  // An explicit visit to / always opens the public home for a completed account.
  const page = u?.onboarding ? "membership" :
    u && ["login", "email", "company", "signup", "membership", "projects"].includes(path)
      ? u.role
      : path;
  const activity = useActivity(u,page);
  const canBrowse = !u || brand || studio;
  const discover = page === "" || page === "explore" || ((!u || brand) && page === "saved");
  const job = jobs.find((j) => j.id == current);
  const chat = useProjectChat(
    data.messagesEnabled && page === u?.role ? u.id : undefined, jobs, brand, current,
  );
  const available = studios.filter(a => !!a.isQA === !!u?.isQA);
  const partner = data.qaPartner;
  const pairedStudio = brand && partner ? available.find(s => s.id === partner.id) : undefined;
  useEffect(() => enlarge(false), [zoom]);
  const sequence = useRef(0);
  const listScroll = useRef<number | null>(null);
  const uploadRequestKeys = useRef(new WeakMap<File, string>());
  const loginIntent = useRef<"chat" | "request" | { board: number } | "post" | null>(null);
  const [openChatAfterLogin, setOpenChatAfterLogin] = state(false);
  const load = async () => {
    const id = ++sequence.current;
    const next = await api("state");
    if (id === sequence.current) set(next);
  };
  useEffect(() => {
    const refresh = () => load().catch((e) => err(e.message));
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, []);
  // Sync the other participant's progress only on idle local QA screens.
  const syncTeam = data.localQA && u?.active && (studio || brand) && page === u.role && !busy && !modal && !zoom &&
    (!job || (!nextJob(job, brand) && !["철회", "거절"].includes(job.status)));
  useEffect(() => {
    if (!syncTeam) return;
    let loading = false;
    const timer = window.setInterval(async () => {
      if (loading || document.hidden || document.activeElement?.matches("input, textarea, select, [contenteditable]")) return;
      loading = true;
      try {
        await load();
      } catch {
        // Retry on the next tick without interrupting the workspace.
      } finally {
        loading = false;
      }
    }, 12000);
    return () => window.clearInterval(timer);
  }, [syncTeam, u?.id, current]);
  useEffect(() => {
    view("");
    expand(false);

    if (!u || (["new", "post"].includes(modal) && !brand) || (modal === "toggle" && !admin)) {
      show("");
      select(undefined);
    }
  }, [u?.id]);

  useEffect(() => {
    if (data.user === null && dashboards.includes(path)) {
      const url = new URL(location.href);
      url.searchParams.set("dashboard", path);
      url.pathname = "/login";
      history.replaceState(history.state, "", url);
      as(path);
      route("login");
    } else if (u && path !== page) {
      const resume = dashboardBookmark();
      const hash = resume && resume.target !== u.role ? "" : location.hash;
      history.replaceState({}, "", "/" + page + hash);
      if (!hash) open(0);
      route(page);
    }
  }, [page, path, u]);

  function mayClose() {
    return !document.querySelector(".wizard[data-dirty]") || window.confirm(
      document.querySelector(".wizard .draftNote")?.textContent?.includes("못했어요")
        ? "임시 저장에 실패했습니다. 내용을 버리고 닫을까요?"
        : "의뢰서를 닫을까요? 이 탭에서 같은 의뢰 방식을 다시 열면 이어 쓸 수 있어요."
    );
  }
  useEffect(() => {
    load().catch((e) => err(e.message));
    const pop = () => {
      const next = here();
      route(next.path);
      open(next.id);
      choose(next.item);
      filter(categoryFromLocation());
      setOnlyNew(onlyNewFromLocation());
      load().catch((e) => err(e.message));
      show("");
      err("");
      if (
        !["studios", "product"].includes(next.path) &&
        listScroll.current !== null
      ) {
        const top = listScroll.current;
        listScroll.current = null;
        requestAnimationFrame(() => window.scrollTo(0, top));
      }
    };
    window.addEventListener("popstate", pop);
    const esc = (e) => {
      if (e.key == "Escape") {
        if (!document.querySelector(".zoom") && mayClose()) show("");
        view("");
        err("");
        expand(false);
      }
    };
    window.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("popstate", pop);
      window.removeEventListener("keydown", esc);
    };
  }, []);
  useEffect(() => {
    save(brand ? data.saved || [] : []);
  }, [brand, data.saved]);
  function go(p = "", id = 0, category?: string, newcomers = false) {
    const resume = !u && ["email", "login"].includes(p) ? dashboardBookmark() : null;
    if (!["login", "email", "company", "signup", "membership"].includes(p)) loginIntent.current = null;
    if (!["login","email","company","signup","membership"].includes(p))memberIntent.current="";
    if(!["signup","membership","profile"].includes(p))guestDraft.current=null;
    const chosenCategory = p === "explore" && category && groupFor(category) ? category : "";
    const query = chosenCategory
      ? "?" + new URLSearchParams({ category: chosenCategory })
      : p === "explore" && newcomers ? "?filter=new"
      : resume ? "?dashboard=" + resume.target : "";
    if (resume) id = resume.id;
    visit(p, id, query);
    route(p);
    open(id);
    show("");
    err("");
    expand(false);
    search("");
    pickCut("");
    filter(chosenCategory || "전체");
    setOnlyNew(query === "?filter=new");
    window.scrollTo(0, 0);
    load().catch((e) => err(e.message));
  }
  /** 신규 입점 스튜디오만 볼지 정하고, 새로고침해도 남도록 주소에 적는다. */
  function showOnlyNew(on: boolean) {
    setOnlyNew(on);
    if (location.pathname === "/explore") {
      const url = new URL(location.href);
      if (on) url.searchParams.set("filter", "new");
      else url.searchParams.delete("filter");
      history.replaceState(history.state, "", url);
    }
  }
  function filterExplore(category: string) {
    filter(category);
    if (location.pathname === "/explore") {
      const url = new URL(location.href);
      if (category === "전체") url.searchParams.delete("category");
      else url.searchParams.set("category", category);
      history.replaceState(history.state, "", url);
    }
  }
  // 목록의 검색어와 분야, 스크롤 위치를 남겨 두고 스튜디오 페이지로 이동한다.
  function openStudio(st, start = 0, tab = "") {
    const recentKey="recent:"+(u?.id||0);
    const recent=readDraft(recentKey);
    writeDraft(recentKey,[st.id,...(Array.isArray(recent)?recent:[]).filter(id=>id!==st.id)].slice(0,6));
    listScroll.current = window.scrollY;
    visit("studios", st.id);
    select({ ...st, start, tab });
    route("studios");
    open(st.id);
    show("");
    err("");
    expand(false);
    window.scrollTo(0, 0);
  }
  const fromStudio = useRef(false);
  /** 상품별 촬영 의뢰 페이지를 연다. 고르던 견적 조건은 이어서 쓴다. */
  function openProduct(st, name: string, quote?) {
    const next = Math.max(
      1,
      st.services.findIndex((r) => r.specialty === name) + 1,
    );
    const hash = `${st.id}-${next}`;
    select({ ...st, start: 0, tab: "products", quote });
    choose(next);
    if (page === "product")
      history.replaceState({}, "", location.href.replace(/[^-#]*$/, "" + next));
    else {
      fromStudio.current = page === "studios";
      visit("product", hash);
      route("product");
      open(st.id);
      window.scrollTo(0, 0);
    }
    show("");
    err("");
  }
  const saving = useRef(new Set<number>());
  /** 누르는 즉시 화면을 바꾸고, 저장하지 못하면 되돌린다. */
  async function bookmark(id: number) {
    if (!brand) {
      as("brand");
      dialog("login");
      return;
    }
    if (saving.current.has(id)) return;
    const marked = saved.includes(id);
    const mark = (on: boolean) => {
      // 저장 전에 요청한 목록이 늦게 도착해 화면을 덮어쓰지 않게 한다.
      sequence.current++;
      set((d) => ({
        ...d,
        saved: [
          ...(d.saved || []).filter((other) => other !== id),
          ...(on ? [id] : []),
        ],
        studios: d.studios.map((s) =>
          s.id === id
            ? { ...s, savedCount: (s.savedCount || 0) + (on ? 1 : -1) }
            : s,
        ),
      }));
    };
    saving.current.add(id);
    err("");
    mark(!marked);
    try {
      await api("bookmark", { id, saved: !marked });
      sequence.current++;
    } catch (e) {
      mark(marked);
      err(e instanceof Error ? e.message : String(e));
    } finally {
      saving.current.delete(id);
    }
  }
  function studioPage() {
    const st = studios.find((a) => a.id === current);
    if (!st)
      return (
        <div className="empty">
          공개된 스튜디오를 찾을 수 없습니다.{" "}
          <button onClick={() => go(canBrowse ? "explore" : u.role)}>
            돌아가기
          </button>
        </div>
      );
    return (
      <StudioPage
        key={page + st.id}
        studio={st}
        product={page === "product" ? st.services?.[item - 1]?.specialty : ""}
        openProduct={(name, quote) => openProduct(st, name, quote)}
        kept={pick?.id === st.id ? pick.quote : undefined}
        studios={studios.filter((a) => !!a.isQA === !!st.isQA)}
        start={pick?.id === st.id ? pick.start : 0}
        first={pick?.id === st.id ? pick.tab : ""}
        sample={!!st.demo}
        saved={saved}
        savedCount={st.savedCount || 0}
        canRequest={!u || brand}
        u={u}
        api={api}
        open={(target) => openStudio(target)}
        login={() => {
          as("brand");
          dialog("login");
        }}
        bookmark={bookmark}
        request={(target, quote) => request({ ...target, quote })}
        toStudio={() =>
          fromStudio.current ? history.back() : go("studios", st.id)
        }
        back={() =>
          listScroll.current !== null
            ? history.back()
            : go(canBrowse ? "explore" : u.role)
        }
      />
    );
  }
  function dialog(m = "", st?: any) {
    err("");
    if (m === "login" || m === "join") {
      select(st);
      go(m === "login" ? "login" : "company");
      return;
    }
    show(m);
    select(st);
    expand(false);
  }
  async function run(fn) {
    if (busy) return;
    wait(true);
    err("");
    try {
      await fn();
    } catch (e) {
      err(e instanceof Error ? e.message : String(e));
    } finally {
      wait(false);
    }
  }
  const auth = (b) =>
    run(async () => {
      const resume = dashboardBookmark();
      const a = await api("auth", b);
      if (b.mode === "out") { clearDraft(); guestDraft.current = null; }
      const intent = loginIntent.current;
      setOpenChatAfterLogin(a?.role === "brand" && intent === "chat");
      await load();
      view("");
      if (a?.onboarding) return go("membership");
      guestDraft.current=null;
      if (intent && typeof intent === "object" && a?.role === "studio") return go("board", intent.board);
      if (intent === "post" && a?.role === "brand") {
        go("requests");
        dialog("post");
        return;
      }
      if (resume?.id && resume.target === a?.role) return go(a.role, resume.id);
      go(a?.role === "studio" && !a.cover ? "profile" : a?.role || "");
      if (
        a?.role == "brand" &&
        (intent === "request" || pick?.cover) &&
        ["login", "company", "email", "signup"].includes(page)
      )
        dialog("new", pick && !!pick.isQA === !!a.isQA ? pick : undefined);
    });
  function form(fn) {
    return (e) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      run(() => fn(Object.fromEntries(f)));
    };
  }
  async function upload(file, id = 0) {
    const limit = id ? MAX_UPLOAD_BYTES : PORTFOLIO_BYTES;
    if (!file?.size || file.size > limit)
      throw Error(`${limit / 1_000_000}MB 이하의 JPG·PNG 파일을 선택하세요.`);
    let requestKey = uploadRequestKeys.current.get(file);
    if (!requestKey) {
      requestKey = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
        byte.toString(16).padStart(2, "0"),
      ).join("");
      uploadRequestKeys.current.set(file, requestKey);
    }
    const f = new FormData();
    f.append("file", file);
    try {
      return await api("upload?job=" + id, f, { "Idempotency-Key": requestKey });
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new UnconfirmedSaveError();
    }
  }
  async function act(action, j, b = {}) {
    let id;
    try {
      id = await api("job", {
        action,
        id: j?.id,
        version: j?.events.length,
        ...b,
      });
      await load();
    } catch (error) {
      if (["new", "deliver", "pass"].includes(action) && error instanceof TypeError) {
        throw new UnconfirmedSaveError();
      }
      throw error;
    }
    if (page !== u.role || current !== id) go(u.role, id);
    else window.scrollTo(0, 0);
  }
  function request(st?: any) {
    if (brand && st && !!st.isQA !== !!u.isQA) return dialog("detail", st);
    if (!brand) {
      if (!u) { loginIntent.current = "request"; requestedStudio.current = st; }
      as("brand");
      dialog(u ? "switch" : "login", st);
      return;
    }
    dialog("new", st ?? pairedStudio);
  }
  function publishPost() {
    if (brand) return dialog("post");
    loginIntent.current = "post";
    as("brand");
    dialog("login");
  }
  function handle(p) {
    if(p==="membership")return go(u.role==="studio"?"profile":"brand");
    if (p == "new") return go("requests");
    if (p == "projects") return u ? go(u.role) : dialog("login");
    go(p);
  }
  const nav = u?.role === "chat_viewer" ? [["chat_viewer", "대화 열람"]] : admin
    ? [
        ["admin", "운영 현황"],
        ["members", "회원 관리"],
        ["reviews", "입점 심사"],
        ["audit", "변경 이력"],
      ]
    : studio
      ? [
          ["board", "공개프로젝트"],
          ["applications", "지원 내역"],
          ["studio", "작업 관리"],
          ["profile", freelancer ? "프리랜서 정보" : u.cover ? "입점 정보" : "입점 등록"],
          ...(u.active && data.deliveryEnabled ? [["studio-tools", "프로그램 설치"]] : []),
          ["", "홈"],
        ]
      : brand
        ? [
            ["explore", "스튜디오 찾기"],
            ["freelance", "프리랜서"],
            ["board", "공개프로젝트"],
            ["brand", "내 프로젝트"],
            ["guide", "이용 가이드"],
            ["new", "새 촬영 의뢰"],
          ]
        : [
            ["explore", "스튜디오 찾기"],
            ["freelance", "프리랜서"],
            ["board", "공개프로젝트"],
            ["guide", "이용 가이드"],
          ];
  async function saveProfile(values, photos, progress) {
    const paths: string[] = [];
    const total = photos.filter((p) => !p.path).length;
    let current = 0;
    for (const p of photos) {
      if (!p.path) progress(`사진 업로드 중 · ${++current} / ${total}`);
      paths.push(p.path || (await upload(p.file)));
    }
    progress("입점 정보 저장 중…");
    await api("profile", {
      ...values,
      photo: paths[0],
      gallery: paths.slice(1),
      workCategories: photos.map((p) => p.category),
      workShots: photos.map((p) => p.shot),
      workFiles: photos.map((p) => p.file?.name || ""),
    });
    go("studio");
  }
  function workspace() {
    if (!u)
      return (
        <div className="panel narrow">
          <AdminLogin {...{ form, auth, labels, demo }} />
          <div className="actions">
            <button onClick={() => go("")}>홈으로 돌아가기</button>
            <button onClick={() => { as("brand"); go("login"); }}>일반 회원 로그인</button>
          </div>
        </div>
      );
    if (u.role === "chat_viewer") return <DemoChatViewer />;
    if (
      page != u.role &&
      !(studio && (page == "profile" || (page == "studio-tools" && u.active && data.deliveryEnabled))) &&
      !(admin && ["members", "audit", "reviews"].includes(page))
    )
      return (
        <div className="empty">
          이 페이지에 접근할 수 없습니다.{" "}
          <button onClick={() => go(u.role)}>내 화면으로</button>
        </div>
      );
    if (admin) return <Admin {...{ page, data, u, labels, dialog, go, run, load, busy }} />;
    if (page == "studio-tools") return <StudioTools go={go} />;
    if (page == "profile")
      return (
        <Profile
          key={u.id}
          u={u}
          cats={cats}
          options={data.profileOptions}
          preview={() => openStudio(u)}
          run={run}
          save={saveProfile}
          busy={busy}
        />
      );
    if (job)
      return (
        <Project
          key={job.id}
          chatButton={chat.trigger(job)}
          repeatStudio={brand && u.active ? available.find(s=>s.id===job.sid) : null}
          deliveryEnabled={data.deliveryEnabled}
          {...{ job, brand, act, form, run, upload, view, go, u, request }}
          refresh={load}
        />
      );
    return (
      <Workspace
        key={u.id}
        chatButton={chat.trigger}
        name={u.name}
        brand={brand}
        freelancer={freelancer}
        jobs={jobs}
        hasProfile={!!u.cover}
        review={data.profileOptions?.review}
        onCreate={() => go(brand ? "requests" : "profile")}
        onOpen={(id) => go(u.role, id)}
        onRefresh={() => run(load)}
        controls={
          <>
            {u.active && <Opportunities activity={activity} brand={brand} user={u} go={go}/>}
            {partner && (
              <div className="team-pair">
                {pairedStudio && <img src={pairedStudio.cover} alt="" />}
                <div>
                  <small>QA {partner.number} · 테스트 {brand ? "스튜디오" : "브랜드"}</small>
                  <strong>{partner.name || (brand
                    ? "같은 번호의 스튜디오가 의뢰를 받을 수 없습니다. 입점 승인과 계정 상태를 확인하세요."
                    : "같은 번호의 브랜드 계정 상태를 확인하세요.")}</strong>
                </div>
                {pairedStudio && (
                  <button className="primary" onClick={() => request(pairedStudio)}>이 스튜디오에 의뢰</button>
                )}
                {studio && partner.name && <span>브랜드가 보낸 의뢰는 아래 목록에 자동으로 표시됩니다.</span>}
              </div>
            )}
            {!u.active && (
              <p className="warn">
                구독이 중지되었습니다. 관리자에게 복구를 요청하세요.
              </p>
            )}
            {studio && data.demoStudios?.includes(u.id) && (
              <label className="demo">
                시연용 스튜디오 전환
                <select
                  value={u.id}
                  onChange={(e) => auth({ mode: "demo", id: +e.target.value })}
                >
                  {studios
                    .filter((a) => data.demoStudios.includes(a.id))
                    .map((a) => (
                      <option value={a.id} key={a.id}>
                        {a.name}
                      </option>
                    ))}
                </select>
              </label>
            )}
          </>
        }
      />
    );
  }
  if (data.user === undefined)
    return <div className="empty">{error || "로그인 상태 확인 중…"}</div>;
  if (u?.onboarding) return <MemberSetup key={u.id} u={u} initial={memberIntent.current} busy={busy} error={error}
    logout={()=>auth({mode:"out"})}
    submit={(b)=>run(async()=>{
      const result=await api("membership",b);
      memberIntent.current="";
      await load();
      if(result.memberType!=="freelancer")guestDraft.current=null;
      clearDraft("talent:guest");
      const intent = loginIntent.current;
      const chosen = requestedStudio.current;
      requestedStudio.current = null;
      if (result.role === "brand" && intent === "post") {
        go("requests");
        dialog("post");
      } else if (result.role === "brand" && intent === "request") {
        go("requests");
        dialog("new", chosen && !!chosen.isQA === !!u.isQA ? chosen : undefined);
      } else if (result.role === "studio" && typeof intent === "object" && intent) {
        go("board", intent.board);
      } else {
        go(result.role==="brand"?"brand":"profile");
      }
    })}/>;
  if (page === "business") return <Business {...{ u, go }} />;
  const accessPage = ["membership", ...dashboards, "profile", "projects", "studio-tools", "applications"].includes(page)
    ? "login"
    : page;
  if (!u && ["login", "company", "signup", "email"].includes(accessPage))
    return (
      <Access
        key={accessPage}
        page={accessPage}
        localQA={data.localQA}
        {...{ go, role, as, auth, busy, error, form, demo, labels }}
      />
    );
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="logo" onClick={() => go("")}>
            {page === "brand" ? (
              <BrandLogo />
            ) : (
              <>
                <img src={lens} alt="" />
                ppadeon
              </>
            )}
          </button>
          {expanded && (
            <button className="navDismiss" aria-label="메뉴 닫기" onClick={() => expand(false)} />
          )}
          <nav id="site-navigation" className={expanded ? "expanded" : ""}>
            {nav.map(([p, l]) => (
              <button
                key={p}
                data-board-nav={p === "board" ? "" : undefined}
                aria-current={page === p || (p === "new" && page === "requests") ? "page" : undefined}
                className={p === "new" ? "startRequest" : page == p ? "selected" : ""}
                onClick={() => handle(p)}
              >
                {l}
              </button>
            ))}
          </nav>
          <div className="row right">
            {canBrowse && (
              <button aria-label="검색" onClick={() => go("explore")}>
                <Search />
              </button>
            )}
            {u ? (
              <>
                {!admin && (
                  <button
                    aria-label="알림"
                    onClick={() => {
                      load();
                      dialog("alerts");
                    }}
                  >
                    <Bell size={21} />
                    {activity.signals.length>0 && <span className="alertDot" aria-hidden="true"/>}
                  </button>
                )}
                {brand && (
                  <button aria-label="북마크" onClick={() => go("saved")}>
                    <Bookmark />
                  </button>
                )}
                <button className="account" aria-label={u.name} onClick={() => dialog("account")}>
                  <UserRound size={20} />
                  <span>{u.name}</span>
                </button>
              </>
            ) : (
              <>
                <button
                  className="join"
                  onClick={() => {
                    as("brand");
                    dialog("login");
                  }}
                >
                  회원가입/로그인
                </button>
                <button
                  className="businessMenu businessButton"
                  onClick={() => {
                    as("brand");
                    go("business");
                  }}
                >
                  브랜드
                </button>
              </>
            )}
            <button
              className="menu"
              aria-label="메뉴"
              aria-controls="site-navigation"
              aria-expanded={expanded}
              onClick={() => expand(!expanded)}
            >
              {expanded ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {studio && data.profileOptions?.review === "pending" && <p role="status">입점 심사 중입니다. 승인 후 검색에 공개됩니다.</p>}
        {studio && data.profileOptions?.review === "returned" && <p role="status">입점 보완 요청 · {data.profileOptions.reason} — 입점 정보에서 수정 후 다시 신청하세요.</p>}
        {(admin || u?.role === "chat_viewer") && (
          <button onClick={() => auth({ mode: "out" })}>로그아웃하고 홈으로</button>
        )}
        {page==="freelance"||page==="creators" ? (
          <Talent {...{u,go,studios,openStudio}} list={page==="creators"} publish={publishPost} register={()=>go(freelancer?"profile":"freelance-register")}/>
        ) : canBrowse && (page==="freelance-register"|| (freelancer&&page==="profile")) ? (
          <RegisterTalent key={u?.id||0} {...{u,go,run,busy}} save={saveProfile} options={data.profileOptions}
            draft={freelancer&&!u.cover?guestDraft.current:null} enter={(target,draft)=>{guestDraft.current=draft;memberIntent.current="freelancer";as("studio");go(target)}} logout={()=>auth({mode:"out"})}/>
        ) : page === "board" || (page === "applications" && studio) || (page === "requests" && (!u || brand)) ? (
          <ShootBoard
            key={[u?.id, page, current,wizardVersion].join("-")}
            {...{page, current, u, go, run, busy, openStudio}}
            studios={available}
            publish={publishPost}
            reuse={(brief,editing)=>dialog("post",{repeat:{...brief,editing}})}
            loginStudio={() => {
              loginIntent.current = { board: current };
              as("studio");
              dialog("login");
            }}
            direct={()=>request()}
          />
        ) : discover ? (
          <Discover
            page={page}
            studioViewer={studio}
            activity={activity}
            viewer={u}
            {...{
              studios,
              saved,
              bookmark,
              openStudio,
              go,
              dialog,
              publishPost,
              request: (st) => st ? request(st) : go("requests"),
              as,
              cat,
              filter: filterExplore,
              query,
              search,
              cut,
              pickCut,
              onlyNew,
              showOnlyNew,
            }}
          />
        ) : page === "studios" || page === "product" ? (
          studioPage()
        ) : page == "guide" ? (
          <ShootingGuide
            studio={studio}
            begin={() => go(studio ? "board" : "requests")}
            openStudio={() => go("board")}
          />
        ) : (
          workspace()
        )}
      </main>
      <footer>
        <div className="wrap between">
          <b>ppadeon</b>
          {!admin && <button onClick={() => go("guide")}>이용 가이드</button>}
          {demo && !u && <button onClick={() => go("admin")}>관리자</button>}
          {demo && <small>로컬 데모 · 예시 스튜디오</small>}
        </div>
      </footer>
      {modal && (
        <div
          className="veil"
          onMouseDown={(e) =>
            !["new","post"].includes(modal) && e.target === e.currentTarget && dialog()
          }
        >
          <div
            className={"modal " + (["new","post"].includes(modal) ? "wide" : "")}
            role="dialog"
            aria-modal="true"
          >
            <button
              className="close"
              aria-label="닫기"
              onClick={() => { if (!busy && mayClose()) dialog(); }}
            >
              <X />
            </button>

            {(modal === "new" || modal === "post") && brand && (
              <RequestWizard
                key={wizardVersion}
                draftKey={requestKey(u.id, modal === "post", pick)}
                repeat={pick?.repeat}
                restart={() => restartWizard(n => n + 1)}
                posting={modal === "post"}
                brandName={u.name}
                studios={available}
                picked={pick}
                templates={u.active ? jobs : []}
                send={(b) => run(async () => {
                  if (modal === "post") {
                    const source=pick?.repeat;
                    const id=await api(source?.editing ? "board/"+source.id+"/edit" : "board", {...b, revision:source?.revision || 0});
                    if (page==="board" && current===id) restartWizard(n=>n+1);
                    go("board", id);
                  }
                  else await act("new", null, b);
                  clearDraft(requestKey(u.id, modal === "post", pick));
                })}
              />
            )}
            {modal === "detail" && (
                <StudioDetail studio={pick} request={request} view={view} viewer={u} />
            )}
            {modal == "alerts" && (
              <>
                <h2>프로젝트 알림</h2>
                <Notices activity={activity} go={go} brand={brand}/>
                {!jobs.length && !activity.signals.length && <p>진행 중인 프로젝트가 없습니다.</p>}
                {jobs
                  .flatMap((j) =>
                    j.events.map((e, i) => ({
                      ...e,
                      id: j.id,
                      title: j.title,
                      i,
                    })),
                  )
                  .sort((a, b) => b.time.localeCompare(a.time) || b.i - a.i)
                  .map((e, i) => (
                    <button
                      key={i}
                      className="line"
                      onClick={() => go(u.role, e.id)}
                    >
                      <b>
                        {e.title} · {displayStage(e.status)}
                      </b>
                      <span>{e.note}</span>
                      <small>
                        {e.by} · {e.time}
                      </small>
                    </button>
                  ))}
              </>
            )}
            {modal == "account" && (
              <>
                <h2>{u?.name}</h2>
                <p>
                  {freelancer?"프리랜서":u.memberType==="business"?"사업자 · "+labels[u.role]:labels[u?.role]} · {u?.active ? "활성" : "중지"}
                </p>
                <div className="actions">
                  <button onClick={() => go(u.role)}>내 작업 공간</button>
                  {studio&&<button onClick={()=>go("profile")}>회원 정보 관리</button>}
                  {data.passwordEnabled && (
                    <button onClick={() => dialog("password")}>
                      비밀번호 변경
                    </button>
                  )}
                  <button onClick={() => auth({ mode: "out" })}>
                    로그아웃
                  </button>
                </div>
                <DemoButtons {...{ demo, labels, auth }} />
              </>
            )}
            {modal === "password" && (
              <>
                <h2>비밀번호 변경</h2>
                <form
                  onSubmit={form(async (b) => {
                    if (b.new !== b.confirm)
                      throw Error("새 비밀번호가 일치하지 않습니다.");
                    await api("password", { current: b.current, new: b.new });
                    dialog("passwordDone");
                  })}
                >
                  <Field
                    type="password"
                    name="current"
                    autoComplete="current-password"
                    label="현재 비밀번호"
                  />
                  <Field
                    type="password"
                    name="new"
                    label="새 비밀번호 (12자 이상)"
                    minLength={12}
                    autoComplete="new-password"
                  />
                  <Field
                    type="password"
                    name="confirm"
                    label="새 비밀번호 확인"
                    autoComplete="new-password"
                  />
                  <p>다른 기기의 로그인은 종료됩니다.</p>
                  <button className="primary">비밀번호 저장</button>
                </form>
              </>
            )}
            {modal === "passwordDone" && (
              <>
                <h2>변경 완료</h2>
                <p>비밀번호가 변경되었습니다.</p>
                <button className="primary" onClick={() => dialog()}>
                  확인
                </button>
              </>
            )}
            {modal == "switch" && (
              <>
                <h2>브랜드 계정이 필요합니다</h2>
                <button
                  className="primary"
                  onClick={() => auth({ mode: "out" })}
                >
                  로그아웃
                </button>
                <DemoButtons {...{ demo, labels, auth }} />
              </>
            )}
            {modal == "toggle" && (
              <form
                onSubmit={form(async (b) => {
                  await api("toggle", {
                    id: pick.id,
                    active: pick.active,
                    ...b,
                  });
                  await load();
                  dialog();
                })}
              >
                <h2>{pick.name}</h2>
                <Field type="area" label="변경 사유" name="reason" />
                <button className="primary">
                  구독 {pick.active ? "중지" : "복구"} 확정
                </button>
              </form>
            )}
          </div>
        </div>
      )}
      {zoom && (
        <div
          className={"veil zoom" + (enlarged ? " isLarge" : "")}
          onClick={() => view("")}
        >
          <img
            src={zoom}
            alt="촬영본 확대"
            onClick={(e) => {
              e.stopPropagation();
              enlarge(!enlarged);
            }}
          />
          <button className="close">
            <X />
          </button>
        </div>
      )}
      {error && (
        <button className="toast" onClick={() => err("")}>
          {error}　×
        </button>
      )}
        {brand && <BrandChatbot key={u.id} brandId={u.id} go={go} studios={studios} request={request} openStudio={openStudio} initiallyOpen={openChatAfterLogin} />}
      {!u && ["", "explore", "saved"].includes(page) && (
        <button className="chatbotFab" aria-label="업무 도우미 챗봇 열기" onClick={() => {
          loginIntent.current = "chat";
          as("brand");
          dialog("login");
        }}><MessageCircle size={23} /><span>업무 도우미 챗봇 열기</span></button>
      )}
      {chat.dialog}
      {busy && <div className="busy" />}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
