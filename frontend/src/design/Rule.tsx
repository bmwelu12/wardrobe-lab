type Weight = "primary" | "secondary" | "hair";

const weights: Record<Weight, string> = {
  primary: "border-t border-black",
  secondary: "border-t border-espresso",
  hair: "border-t border-bone",
};

export function Rule({ weight = "hair", className = "" }: { weight?: Weight; className?: string }) {
  return <hr className={`${weights[weight]} ${className}`} />;
}
