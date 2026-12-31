import { won } from "./fields";
export type StudioPrices = {
  price: number | null;
  services?: {
    specialty: string;
    price: number;
    unit: string;
    status?: string;
  }[];
};
export function startingPrice(studio: StudioPrices) {
  if (studio.price == null) return "가격 문의";
  const first = studio.services?.find((r) => r.price === studio.price);
  return (first ? "1" + first.unit + " " : "") + won(studio.price) + "~";
}
export function ServicePrices({ studio }: { studio?: StudioPrices }) {
  if (!studio?.services?.length) return null;
  return (
    <dl className="servicePrices">
      {studio.services.map((r) => (
        <div key={r.specialty}>
          <dt>{r.specialty}</dt>
          <dd>
            {won(r.price)} / 1{r.unit}
            {r.status && r.status !== "공개" && <small> · {r.status}</small>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
