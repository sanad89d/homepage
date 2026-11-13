window.addEventListener("load", () => {
  setTimeout(() => {
    const el = document.querySelector('[data-path="Bookmarks bar › Games"]');
    let err = "none";
    let y1 = 0, y2 = 0;
    try { el.scrollIntoView({ block: "start" }); y1 = window.scrollY; } catch (e) { err = e.message; }
    try { window.scrollTo(0, el.offsetTop); y2 = window.scrollY; } catch (e) { err += " | " + e.message; }
    document.body.insertAdjacentHTML("beforeend",
      "<div id='test-out'>ERR:" + err + " | SIV-Y:" + y1 + " | OFFSETTOP:" + el.offsetTop + " | SCROLLTO-Y:" + y2 + " | DOC-H:" + document.documentElement.scrollHeight + "</div>");
    document.title = "SIV-OK";
  }, 2000);
});
