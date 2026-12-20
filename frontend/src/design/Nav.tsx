import { NavLink } from "react-router-dom";

export interface NavItem {
  to: string;
  label: string;
}

export function Nav({ items }: { items: NavItem[] }) {
  return (
    <nav aria-label="Sections" className="mt-6">
      <ul className="flex flex-wrap gap-x-8 gap-y-2">
        {items.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `font-serif text-body transition-colors hover:text-oxblood ${
                  isActive
                    ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]"
                    : "text-espresso"
                }`
              }
            >
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
