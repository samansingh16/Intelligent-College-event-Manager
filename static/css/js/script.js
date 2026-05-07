function setTheme(theme) {
    if (theme === "dark") {
        document.body.classList.add("dark");
        document.body.classList.remove("light");
    } else {
        document.body.classList.add("light");
        document.body.classList.remove("dark");
    }

    localStorage.setItem("theme", theme);
}

// Apply theme on every page load
window.onload = function () {
    let theme = localStorage.getItem("theme") || "light";
    setTheme(theme);
};