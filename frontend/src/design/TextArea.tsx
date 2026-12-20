import { useId, type TextareaHTMLAttributes } from "react";

export function TextArea({
  label,
  className = "",
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="label text-taupe">
        {label}
      </label>
      <textarea
        id={id}
        rows={3}
        className="resize-y border-b border-espresso bg-transparent py-1.5 font-serif text-body text-black outline-none placeholder:text-taupe focus:border-oxblood"
        {...props}
      />
    </div>
  );
}
