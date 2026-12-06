// Not loaded by any page right now. The background lives in background.js.
// Kept for the project hover popup below; to bring it back, uncomment it and
// add <script src="script.js"></script> at the end of index.html.

/* PROJECT HOVER POPUP: disabled for now, revisit later

// Project image follows the cursor on hover
document.querySelectorAll(".project").forEach((project) => {
  const img = project.querySelector(".project-img");
  if (!img) return;
  project.addEventListener("mouseover", () => {
    img.style.display = "block";
  });
  project.addEventListener("mouseout", () => {
    img.style.display = "none";
  });
  project.addEventListener("mousemove", (e) => {
    // Flip to the other side of the cursor if the image would go off-screen,
    // then clamp so it always stays fully inside the window
    const { width, height } = img.getBoundingClientRect();
    let left = e.clientX;
    let top = e.clientY;
    if (left + width > window.innerWidth) left = e.clientX - width;
    if (top + height > window.innerHeight) top = e.clientY - height;
    left = Math.max(0, Math.min(left, window.innerWidth - width));
    top = Math.max(0, Math.min(top, window.innerHeight - height));
    img.style.left = left + "px";
    img.style.top = top + "px";
  });
});

END PROJECT HOVER POPUP */
