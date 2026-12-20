import { useId, type InputHTMLAttributes } from "react";

export function TextInput({
  label,
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="label text-taupe">
        {label}
      </label>
      <input
        id={id}
        className="border-b border-espresso bg-transparent py-1.5 font-mono text-body text-black outline-none placeholder:text-taupe focus:border-oxblood"
        {...props}
      />
    </div>
  );
}
