const garments = {
  의류: [
    "M17 6 6 11 2 23 11 27 14 21V43H34V21L37 27 46 23 42 11 31 6Q24 17 17 6Z",
    "M16 7Q24 22 32 7M16 39H32",
  ],
  "잡화(ACC)": [
    "M7 16H41L45 42Q24 46 3 42ZM15 16V12A9 9 0 0 1 33 12V16H29V12A5 5 0 0 0 19 12V16Z",
    "M8 20 15 28H33L40 20M22 26H26V31H22Z",
  ],
  이너웨어: [
    "M16 4 7 10 2 38 9 40 14 21 12 43H36L34 21 39 40 46 38 41 10 32 4Z",
    "M16 5 24 19 32 5M24 19V42M15 6 12 14 24 19 36 14 33 6M28 23H33V29H28ZM20 25H21M20 33H21",
  ],
  아웃도어: [
    "M19 4 9 10 3 37 10 40 15 23 13 44H35L33 23 38 40 45 37 39 10 29 4Z",
    "M19 5 15 13 20 14 17 17 24 25 31 17 28 14 33 13 29 5M24 25V43M16 34 20 31M32 34 28 31",
  ],
};

export const groups = Object.keys(garments);
export const genders = ["MEN", "WOMEN"];
/** 의류 MEN, 의류 WOMEN처럼 분류와 성별을 함께 쓴다. 키즈는 나누지 않는다. */
export const categories = [
  ...groups.flatMap((group) => genders.map((gender) => `${group} ${gender}`)),
  "키즈",
];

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
