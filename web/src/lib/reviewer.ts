/** The reviewer's name is remembered on this computer. There is no login, so it is not verified. */
const KEY = "invoice-agent:reviewer";

export const savedReviewer = () => localStorage.getItem(KEY) ?? "";
export const saveReviewer = (name: string) => localStorage.setItem(KEY, name);
