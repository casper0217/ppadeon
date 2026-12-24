export default function Category({ i }) {
  const colors = [
    ["#82b2ff", "#2758f8"],
    ["#ffadd4", "#f14987"],
    ["#c4a8ff", "#8151e6"],
    ["#ffd95e", "#ff8628"],
    ["#7ce3cb", "#10af96"],
    ["#94e2ff", "#3289fb"],
    ["#9ca7c5", "#364461"],
    ["#abb6ce", "#65738d"],
  ][i];
  const fill = "url(#c" + i + ")";
  return (
    <svg
      width="54"
      height="54"
      viewBox="0 0 60 60"
      fill={fill}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={"c" + i} x1="0" x2=".5" y2="1">
          <stop stopColor={colors[0]} />
          <stop offset="1" stopColor={colors[1]} />
        </linearGradient>
      </defs>
      {
        [
          <g>
            {[10, 32].flatMap((x) =>
              [10, 32].map((y) => (
                <rect
                  key={x + "-" + y}
                  x={x}
                  y={y}
                  width="18"
                  height="18"
                  rx="6"
                />
              )),
            )}
          </g>,
          <g transform="rotate(13 30 30)">
            <rect x="17" y="24" width="26" height="30" rx="7" />
            <rect x="22" y="13" width="16" height="13" rx="3" fill="#de4b89" />
            <rect x="25" y="5" width="10" height="12" rx="5" fill="#fda9ce" />
            <rect x="21" y="32" width="18" height="11" rx="3" fill="#fff9" />
          </g>,
          <g transform="rotate(-9 30 30)">
            <path d="M21 10Q30 18 39 10L53 19Q56 21 54 24L49 32L43 29V47Q43 51 39 51H20Q16 51 16 47V29L10 32L5 23Q4 20 8 18Z" />
            <path
              d="M21 11Q30 27 39 11"
              fill="none"
              stroke="#fff9"
              strokeWidth="3"
            />
          </g>,
          <g>
            <path d="M8 35Q10 15 30 15Q50 15 52 35Z" />
            <rect x="5" y="36" width="50" height="6" rx="3" />
            <path d="M15 45H45L41 50H19Z" fill="#ffab41" />
            <circle cx="30" cy="12" r="4" />
            <path
              d="M15 30Q16 24 23 21"
              fill="none"
              stroke="#fff9"
              strokeWidth="3"
              strokeLinecap="round"
            />
          </g>,
          <g>
            <rect x="13" y="10" width="34" height="33" rx="10" />
            <rect x="12" y="42" width="5" height="10" rx="2" fill="#41827b" />
            <rect x="43" y="42" width="5" height="10" rx="2" fill="#41827b" />
            <path d="M6 29Q6 21 15 24Q19 25 19 34H41Q41 22 49 24Q54 24 54 30V39Q54 47 46 47H14Q6 47 6 39Z" />
            <rect x="19" y="31" width="22" height="6" rx="3" fill="#b0f4de" />
          </g>,
          <g>
            <path d="M6 24L18 10H42L54 24L30 52Z" />
            <path
              d="M18 10L22 24L30 10L39 24L42 10M22 24L30 52L39 24"
              fill="#ffffff70"
            />
            <path d="M6 24H54L39 24L30 52L22 24Z" fill="#fff5" />
          </g>,
          <g transform="rotate(12 30 30)">
            <path
              d="M11 37V29A19 19 0 0 1 49 29V37"
              fill="none"
              stroke={fill}
              strokeWidth="7"
            />
            <rect x="7" y="29" width="15" height="22" rx="7" />
            <rect x="38" y="29" width="15" height="22" rx="7" />
          </g>,
          <g>
            <rect x="7" y="12" width="46" height="37" rx="11" />
            {[18, 30, 42].map((x) => (
              <circle key={x} cx={x} cy="31" r="3.3" fill="white" />
            ))}
          </g>,
        ][i]
      }
    </svg>
  );
}
