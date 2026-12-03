const destinations = {
  openAgent: "http://127.0.0.1:8000/",
  shareKit: "http://127.0.0.1:8000/share-kit",
  facebook: "https://www.facebook.com/",
  instagram: "https://www.instagram.com/"
};

for (const [buttonId, url] of Object.entries(destinations)) {
  document.getElementById(buttonId).addEventListener("click", () => {
    chrome.tabs.create({ url });
  });
}