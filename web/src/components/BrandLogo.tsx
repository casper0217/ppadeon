import { useId } from "react";
import "./BrandLogo.css";

export default function BrandLogo() {
  const id = useId();
  return (
    <span
      role="img"
      className="brandFilmLogo"
      aria-label="ppadeon"
      onPointerEnter={(event) => {
        for (const animation of event.currentTarget.getAnimations({
          subtree: true,
        })) {
          animation.currentTime = 0;
        }
      }}
    >
      <svg
        viewBox="120 40 440 340"
        aria-hidden="true"
        className="filmCamera"
        fill="#223b4d"
      >
        <defs>
          <path
            id={id + "-spark"}
            d="M0 -106C3 -92 12 -28 19 -20C27 -13 84 -4 107 0C84 4 27 13 19 20C12 28 3 92 0 106C-4 86 -12 28 -20 20C-28 12 -84 4 -107 0C-84 -4 -28 -12 -20 -20C-12 -28 -4 -86 0 -106Z"
          />
          <radialGradient id={id + "-glow"}>
            <stop stopColor="white" />
            <stop offset="1" stopColor="white" stopOpacity="0" />
          </radialGradient>
        </defs>
        <g transform="rotate(-10 305 258)">
          <rect
            className="filmShutter"
            x="200"
            y="155"
            width="52"
            height="28"
            rx="9"
            fill="#ff5428"
          />
          <rect x="137" y="166" width="336" height="184" rx="30" />
          <path
            d="M137 219H473V318H194V271Q194 248 172 243L137 235Z"
            fill="#ffbf00"
          />
          <path
            d="M313 318L406 219H427L334 318ZM345 318L438 219H473V318Z"
            fill="#009457"
          />
          <rect x="389" y="182" width="53" height="23" rx="6" fill="white" />
          <circle cx="307" cy="265" r="59" fill="white" />
          <circle cx="307" cy="265" r="43" />
          <path
            d="M279 258A29 29 0 0 1 304 236"
            fill="none"
            stroke="white"
            strokeWidth="10"
            strokeLinecap="round"
          />
        </g>
        <g transform="translate(447 148)" fill="white">
          <circle className="filmGlow" r="154" fill={"url(#" + id + "-glow)"} />
          <g transform="rotate(12)">
            <use href={"#" + id + "-spark"} className="filmSpark" />
          </g>
          <g transform="translate(78 -59) scale(.23)">
            <use href={"#" + id + "-spark"} className="filmGlint" />
          </g>
        </g>
      </svg>
      <svg
        viewBox="0 -20 460 94"
        className="filmWordmark"
        aria-hidden="true"
        fill="currentColor"
        fillRule="evenodd"
      >
        <path
          id="brandP"
          d="M0 1H19V7C23 2 29 -1 37 -1C51 -1 62 10 62 27S51 55 37 55C29 55 23 52 19 47V74H0ZM18.5 27A12 12.3 0 1 0 42.5 27A12 12.3 0 1 0 18.5 27Z"
        />
        <use href="#brandP" x="68" />
        <path
          transform="translate(134 0)"
          d="M62 1V54H43V47C39 52 33 55 25 55C11 55 0 44 0 27S11 -1 25 -1C33 -1 39 2 43 7V1ZM19.5 27A12 12.3 0 1 0 43.5 27A12 12.3 0 1 0 19.5 27Z"
        />
        <use href="#brandP" transform="translate(264 54) rotate(180)" />
        <path
          transform="translate(269 0)"
          d="M59 32H19C20 39 24 42 30 42Q38 42 40 37H58C55 48 45 55 30 55C12 55 0 44 0 27C0 10 12 -1 30 -1C49 -1 61 11 59 32ZM19 21H40C39 15 36 12 30 12S20 15 19 21Z"
        />
        <path
          transform="translate(332 0)"
          d="M0 27C0 10 13 -1 31 -1S62 10 62 27S49 55 31 55S0 44 0 27ZM19 27A12 12.3 0 1 0 43 27A12 12.3 0 1 0 19 27Z"
        />
        <path
          transform="translate(400 0)"
          d="M0 1H19V8C23 2 30 -1 39 -1C52 -1 60 8 60 22V54H41V26Q41 15 31 15Q19 15 19 28V54H0Z"
        />
      </svg>
    </span>
  );
}
