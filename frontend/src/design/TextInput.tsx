import { useId, type InputHTMLAttributes } from "react";

export function TextInput({
  label,
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  const id = useId();
  return (
    <label htmlFor={id} className={`flex flex-col gap-1 ${className}`}>
      <span className="label text-taupe">{label}</span>
      <input
        id={id}
        className="border-b border-espresso bg-transparent py-1.5 font-mono text-body text-black outline-none placeholder:text-taupe focus:border-oxblood"
        {...props}
      />
    </label>
  );
}
