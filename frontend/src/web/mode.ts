/** The public web app (`vite --mode web`): the four steps and the rules, with the local
 *  API running in the visitor's browser. The local app is the same code without it. */
export const WEB = import.meta.env.MODE === "web";

/** Where photographs are kept, for the interface's words. */
export const PLACE = WEB ? "this browser" : "this machine";
