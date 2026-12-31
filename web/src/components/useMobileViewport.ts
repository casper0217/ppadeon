import { useEffect } from "react";

// 주소 표시줄은 dvh로 처리하고, 키보드가 레이아웃 위로 올라올 때만 보이는 높이를 사용한다.
export function useMobileViewport() {
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const root = document.documentElement;
    let frame = 0;
    // 키보드가 열린 뒤 모달이 작아지면 입력칸이 하단의 '다음' 버튼 뒤에 남을 수 있다.
    const keepFieldVisible = () => {
      cancelAnimationFrame(frame);
      if (!root.hasAttribute("data-keyboard")) return;
      frame = requestAnimationFrame(() => {
        const field = document.activeElement;
        const modal = field?.closest(".modal, .quoteSheet");
        if (!modal || !field?.matches("input, textarea, select")) return;
        const box = field.getBoundingClientRect();
        const bounds = modal.getBoundingClientRect();
        const footer = modal.querySelector(".wizardFoot")?.getBoundingClientRect();
        const bottom = Math.min(bounds.bottom, footer?.top ?? bounds.bottom);
        if (box.top < bounds.top || box.bottom > bottom) {
          modal.scrollTop += box.top - bounds.top - Math.max(0, (bottom - bounds.top - box.height) / 2);
        }
      });
    };
    const clear = () => {
      cancelAnimationFrame(frame);
      root.style.removeProperty("--visible-height");
      root.style.removeProperty("--visible-top");
      root.removeAttribute("data-keyboard");
    };
    const update = () => {
      if (viewport.scale !== 1 || window.innerHeight - viewport.height < 100) {
        if (root.hasAttribute("data-keyboard")) clear();
        return;
      }
      root.setAttribute("data-keyboard", "");
      root.style.setProperty("--visible-height", viewport.height + "px");
      root.style.setProperty("--visible-top", viewport.offsetTop + "px");
    };
    update();
    viewport.addEventListener("resize", update);
    viewport.addEventListener("resize", keepFieldVisible);
    viewport.addEventListener("scroll", update);
    document.addEventListener("focusin", keepFieldVisible);
    return () => {
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("resize", keepFieldVisible);
      viewport.removeEventListener("scroll", update);
      document.removeEventListener("focusin", keepFieldVisible);
      clear();
    };
  }, []);
}
