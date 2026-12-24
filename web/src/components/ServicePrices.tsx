import { won } from "./fields";
export type StudioPrices = {
  price: number;
  services?: { specialty: string; price: number; unit: string }[];
};
export function startingPrice(studio: StudioPrices) {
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
          </dd>
        </div>
      ))}
    </dl>
  );
}
