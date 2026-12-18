// One sign-in page for everyone. After signing in each role lands on its own screen.
const SCREENS = {"/admin": ["owner"], "/cashier": ["owner", "cashier"], "/kitchen": ["owner", "kitchen"], "/platform": ["platform_admin"]};
function destination(me) {
  const next = new URLSearchParams(location.search).get("next");   // only our own screens, and only if allowed
  return next && SCREENS[next] && SCREENS[next].includes(me.role) ? next : me.home;
}
api("/api/auth/me").then(me => location.replace(destination(me))).catch(() => {});   // already signed in

$("#login").onsubmit = async event => {
  event.preventDefault();
  unlockSound(); askNotificationPermission();      // needs a tap; the screens after sign-in rely on it
  $("#error").textContent = "";
  try {
    const me = await api("/api/auth/login", "POST", {phone: $("#phone").value, password: $("#password").value});
    $("#password").value = "";
    location.replace(destination(me));
  } catch (error) {
    $("#error").textContent = translateSentence(error.message);
  }
};
