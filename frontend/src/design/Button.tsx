import type { ButtonHTMLAttributes } from "react";

type Variant = "solid" | "text";

const variants: Record<Variant, string> = {
  solid:
    "label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood active:bg-oxblood-deep disabled:bg-taupe",
  text: "label text-oxblood underline underline-offset-4 hover:text-oxblood-deep disabled:text-taupe",
};

export function Button({
  variant = "solid",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button type="button" className={`${variants[variant]} ${className}`} {...props} />;
}
