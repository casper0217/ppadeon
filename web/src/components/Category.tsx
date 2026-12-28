const garments = {
  상의: [
    "M17 6 6 11 2 23 11 27 14 21V43H34V21L37 27 46 23 42 11 31 6Q24 17 17 6Z",
    "M16 7Q24 22 32 7M16 39H32",
  ],
  아우터: [
    "M19 4 9 10 3 37 10 40 15 23 13 44H35L33 23 38 40 45 37 39 10 29 4Z",
    "M19 5 15 13 20 14 17 17 24 25 31 17 28 14 33 13 29 5M24 25V43M16 34 20 31M32 34 28 31",
  ],
  팬츠: [
    "M11 4H37L40 44H27L24 19 21 44H8Z",
    "M12 10H36M24 10V16M17 10Q16 16 11 17M31 10Q32 16 37 17",
  ],
  스커트: [
    "M13 8H35L36 14 45 39Q24 45 3 39L12 14Z",
    "M12 14H36M18 15 13 40M24 15V41M30 15 35 40",
  ],
  원피스: [
    "M17 3 11 7 17 20 5 42Q24 48 43 42L31 20 37 7 31 3 24 12Z",
    "M17 20H31M21 25 17 40M27 25 31 40",
  ],
  "투피스/세트": [
    "M18 3 9 7 6 16 13 18 15 14V22H33V14L35 18 42 16 39 7 30 3Q24 12 18 3ZM15 26H33L40 43Q24 47 8 43Z",
    "M16 18H32M15 30H33M23 31 20 43",
  ],
  트레이닝: [
    "M14 4H34L37 20 33 40V45H23V40L24 22 17 41 15 45 6 42 8 37 11 19Z",
    "M14 9H34M30 10 32 20 29 39M17 10 15 23 11 37M9 37 17 40M24 40H33M24 9 21 15M24 9 26 14",
  ],
  "이너웨어/잠옷": [
    "M16 4 7 10 2 38 9 40 14 21 12 43H36L34 21 39 40 46 38 41 10 32 4Z",
    "M16 5 24 19 32 5M24 19V42M15 6 12 14 24 19 36 14 33 6M28 23H33V29H28ZM20 25H21M20 33H21",
  ],
  신발: [
    "M4 15Q12 21 18 12L23 10Q30 24 42 26Q47 27 46 37Q25 40 2 37Z",
    "M3 32Q26 35 45 32M25 15 20 19M29 20 24 23M33 23 29 27M5 22Q11 22 13 31",
  ],
  가방: [
    "M7 16H41L45 42Q24 46 3 42ZM15 16V12A9 9 0 0 1 33 12V16H29V12A5 5 0 0 0 19 12V16Z",
    "M8 20 15 28H33L40 20M22 26H26V31H22Z",
  ],
};

export const categories = [...Object.keys(garments), "키즈"];

export default function Category({ name }: { name: string }) {
  const [shape, details] =
    name === "키즈"
      ? [
          "M11 4H17V13H31V4H37V19L41 25V43H27L24 32 21 43H7V25L11 19Z",
          "M14 15H15M33 15H34M18 19H30V24Q24 30 18 24ZM8 38H21M27 38H40",
        ]
      : garments[name];
  return (
    <svg
      width="80"
      height="80"
      viewBox="-18 -18 84 84"
      aria-hidden="true"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      <g transform="translate(6.72 6.72) scale(.72)">
        <path d={shape} fill="white" stroke="white" />
        <path d={details} fill="none" stroke="#485158" strokeWidth="1.6" />
      </g>
      <circle
        className="iris"
        cx="24"
        cy="24"
        r="29"
        fill="none"
        stroke="#394249"
        strokeWidth="0"
      />
      <circle
        className="flash"
        cx="24"
        cy="24"
        r="41"
        fill="white"
        opacity="0"
      />
    </svg>
  );
}
