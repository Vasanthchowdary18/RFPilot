const key = "rfpilot-demo";
export const inDemo = () => import.meta.env.MODE === "portfolio" && sessionStorage.getItem(key) === "active";
export const enterDemo = () => sessionStorage.setItem(key, "active");
export const clearDemo = () => sessionStorage.removeItem(key);
export function exitDemo() {
  clearDemo();
  location.replace("/auth");
}
