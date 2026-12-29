const form = document.getElementById("favorite-search-form");

form.addEventListener("submit", async (e) => {
  e.preventDefault();

  const body = new FormData(form);
  // Strips the leading "?"
  const rawQuery = window.location.search.replace(/^\?/, "");
  body.set("query_string", rawQuery);

  const response = await fetch(form.action, {
    method: "POST",
    body,
    headers: { "X-Requested-With": "XMLHttpRequest" },
  });

  if (response.ok) {
    // Close modal, show "Saved!" toast, optionally append to a Favorite Searches list
    closeModal();
    showToast("Search saved");
    return;
  }

  // Handle validation errors (e.g., 400 JSON { errors: { name: ["Required"] } })
  // const data = await response.json().catch(() => null);
  // showFormErrors(data?.errors);
});
