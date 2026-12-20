import { useId, type SelectHTMLAttributes } from "react";

export interface Option {
  value: string;
  label: string;
}

export function Select({
  label,
  options,
  placeholder = "—",
  className = "",
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  options: Option[];
  placeholder?: string;
}) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="label text-taupe">
        {label}
      </label>
      <select
        id={id}
        className="cursor-pointer appearance-none border-b border-espresso bg-transparent py-1.5 pr-6 font-mono text-body text-black outline-none focus:border-oxblood"
        {...props}
      >
        <option value="">{placeholder}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}
