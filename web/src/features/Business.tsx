import { useState } from "react";
import {
  Aperture,
  ArrowRight,
  ClipboardList,
  Camera,
  Images,
} from "lucide-react";
import { api } from "../api";
import { Field } from "../components/fields";

export function Business({ u, go }) {
  const [sent, send] = useState(false),
    [error, err] = useState(""),
    [busy, wait] = useState(false);
  const start = () => go(u?.role || "company");
  return (
    <div className="businessPage">
      <header>
        <div className="bizNav">
          <button className="bizLogo" onClick={() => go("")}>
            <Aperture />
            ppadeon <span>비즈니스</span>
          </button>
          <div className="bizLinks">
            <a href="#solution">촬영 솔루션</a>
            <a href="#workflow">진행 절차</a>
            <button onClick={() => go("explore")}>스튜디오</button>
            <a href="#price">가격 안내</a>
            <a href="#guide">가입 가이드</a>
          </div>
          <div className="bizActions">
            {!u && <button onClick={() => go("login")}>로그인</button>}
            <button className="blue" onClick={start}>
              {u ? "내 작업 공간" : "기업 회원가입"}
            </button>
            <a className="dark" href="#contact">
              도입문의
            </a>
          </div>
        </div>
      </header>
      <section className="bizHero" id="solution">
        <div>
          <strong>브랜드와 스튜디오를 연결하는 촬영 플랫폼</strong>
          <h1>
            제품 촬영을 더 간편하게
            <br />
            의뢰부터 납품까지 한곳에서
          </h1>
          <p>일정과 견적을 조율하고, 테스트 촬영본부터 최종 컷까지 직접 확인하세요.</p>
          <div className="bizActions">
            <button className="blue" onClick={start}>
              {u ? "내 작업 공간" : "기업으로 시작하기"}
            </button>
            <a href="#contact">도입 문의하기</a>
            <a href="#guide">가입 가이드</a>
          </div>
        </div>
      </section>
      <div className="bizBody">
        <section id="workflow">
          <small>촬영 진행 절차</small>
          <h2>브랜드와 스튜디오가 함께 확인하는 세 단계</h2>
          <div className="bizSteps">
            {[
              [
                ClipboardList,
                "일정과 견적 협의",
                "브랜드가 제품과 필요한 컷, 희망 일정을 보내면 스튜디오가 비용과 납기를 제안합니다.",
              ],
              [
                Camera,
                "테스트 촬영 승인 후 본 촬영",
                "대표 제품의 구도와 색감을 먼저 확인합니다. 승인 후 본 촬영일과 납기를 합의합니다.",
              ],
              [
                Images,
                "컷별 검수와 납품",
                "수정이 필요한 사진에 의견을 남기고, 승인한 결과물을 내려받습니다.",
              ],
            ].map(([Icon, title, text]: any) => (
              <article key={title}>
                <Icon />
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
        </section>
        <section id="price">
          <div>
            <small>가격 안내</small>
            <h2>필요한 작업만 견적에 담으세요</h2>
            <p>
              제품 수와 컷 수, 보정 범위에 따라 비용이 달라집니다. 스튜디오가
              제안한 테스트 촬영비, 본 촬영비, 보정비, 기타 추가비용을 확인한 후
              확정하세요.
            </p>
            <button onClick={() => go("explore")}>
              스튜디오 찾아보기 <ArrowRight size={17} />
            </button>
          </div>
          <img src="/photos/samples/A04_05_campaign.webp" alt="가방 제품 촬영 예시" />
        </section>
        <section id="guide">
          <small>가입 가이드</small>
          <h2>기업 정보 입력 후 역할을 선택하세요</h2>
          <p>
            기업명, 사업자등록번호, 산업, 직원 수를 입력합니다. 해외 기업은
            등록번호를 생략할 수 있습니다.
          </p>
          <p>
            촬영을 의뢰하면 브랜드, 촬영을 맡으면 스튜디오를 선택하세요.
            스튜디오는 가입 후 활동명, 전문 분야별 요금과 포트폴리오를 등록하면
            검색에 노출됩니다.
          </p>
          <button onClick={start}>
            {u ? "내 작업 공간" : "기업 회원가입"} <ArrowRight size={17} />
          </button>
        </section>
        <section id="contact">
          <small>도입문의</small>
          <h2>어떤 촬영이 필요한가요?</h2>
          {sent ? (
            <p role="status">
              문의가 접수되었습니다. 관리자 화면에서 확인할 수 있습니다.
            </p>
          ) : (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const data = Object.fromEntries(new FormData(e.currentTarget));
                wait(true);
                err("");
                try {
                  await api("inquiries", data);
                  send(true);
                } catch (e) {
                  err((e as Error).message);
                } finally {
                  wait(false);
                }
              }}
            >
              <Field label="기업명" name="company" maxLength={40} />
              <Field
                label="회신 이메일"
                name="email"
                type="email"
                maxLength={200}
              />
              <Field
                name="message"
                type="area"
                label="문의 내용"
                maxLength={1500}
              />
              <label>
                <input type="checkbox" required name="agree" /> 문의 처리에
                필요한 기업명, 이메일과 문의 내용 저장에 동의합니다.
              </label>
              {error && <p role="alert">{error}</p>}
              <button disabled={busy}>문의 보내기</button>
            </form>
          )}
        </section>
      </div>
    </div>
  );
}
