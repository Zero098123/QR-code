$("#signup").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const body = Object.fromEntries(new FormData(form));
  try {
    const result = await api("/api/auth/signup", "POST", body);
    form.reset();
    $("#message").textContent = result.message + " You can sign in once it is approved.";
  } catch (error) {
    $("#message").textContent = error.message;
  }
};
