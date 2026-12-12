// Update this URL once your FastAPI backend is hosted publicly (e.g. Render/Railway/Fly)
// const API_BASE_URL = "http://127.0.0.1:8000";
const API_BASE_URL = "https://dropship-destroyer.onrender.com".replace(/\/+$/, "");

const searchForm = document.getElementById("search-form");
const queryInput = document.getElementById("query-input");
const currencySelect = document.getElementById("currency-select");
const submitBtn = document.getElementById("submit-btn");
const homeResetBtn = document.getElementById("home-reset-btn");

const errorBanner = document.getElementById("error-banner");
const loadingView = document.getElementById("loading-view");
const homeView = document.getElementById("home-view");
const resultsView = document.getElementById("results-view");

const sourceTypeBadge = document.getElementById("source-type-badge");
const matchedProductName = document.getElementById("matched-product-name");
const storePriceBox = document.getElementById("store-price-box");
const storePriceValue = document.getElementById("store-price-value");
const notesList = document.getElementById("notes-list");

const contentCheapest = document.getElementById("content-cheapest");
const contentBestValue = document.getElementById("content-best-value");
const contentHighestRated = document.getElementById("content-highest-rated");

const notRightBox = document.getElementById("not-right-box");
const aeQueryLabel = document.getElementById("ae-query-label");
const aeSearchLink = document.getElementById("ae-search-link");

function isHttpUrl(text) {
  const lower = text.trim().toLowerCase();
  return lower.startsWith("http://") || lower.startsWith("https://");
}

function normalizeAffiliateUrl(rawUrl) {
  if (!rawUrl) return "#";
  const trimmed = String(rawUrl).trim();
  if (trimmed.startsWith("//")) {
    return `https:${trimmed}`;
  }
  return trimmed;
}

function formatMoney(amount, currency) {
  if (amount === null || amount === undefined || Number.isNaN(Number(amount))) {
    return "Price N/A";
  }
  const num = Number(amount).toFixed(2);
  const symbolMap = {
    AUD: "A$",
    USD: "US$",
    NZD: "NZ$",
    CAD: "CA$",
    GBP: "£",
    EUR: "€",
  };
  const prefix = symbolMap[currency] || `${currency} `;
  return `${prefix}${num}`;
}

function showError(message) {
  errorBanner.textContent = message;
  errorBanner.classList.remove("hidden");
}

function clearError() {
  errorBanner.textContent = "";
  errorBanner.classList.add("hidden");
}

function setLoading(isLoading) {
  submitBtn.disabled = isLoading;
  submitBtn.textContent = isLoading ? "SEARCHING..." : "DESTROY";
  if (isLoading) {
    loadingView.classList.remove("hidden");
    homeView.classList.add("hidden");
    resultsView.classList.add("hidden");
  } else {
    loadingView.classList.add("hidden");
  }
}

function resetToHome() {
  clearError();
  queryInput.value = "";
  if (notRightBox) {
    notRightBox.classList.add("hidden");
  }
  resultsView.classList.add("hidden");
  loadingView.classList.add("hidden");
  homeView.classList.remove("hidden");
}

function renderPickCard(container, item, currency) {
  container.innerHTML = "";

  if (!item) {
    const empty = document.createElement("div");
    empty.className = "empty-pick";
    empty.textContent = "No qualifying AliExpress match found for this slot.";
    container.appendChild(empty);
    return;
  }

  // Image
  const imgWrap = document.createElement("div");
  imgWrap.className = "pick-image-wrap";
  if (item.image_url) {
    const img = document.createElement("img");
    img.className = "pick-image";
    img.src = normalizeAffiliateUrl(item.image_url);
    img.alt = item.title || "AliExpress product";
    img.loading = "lazy";
    img.onerror = () => {
      imgWrap.innerHTML = '<span class="pick-no-image">No Image</span>';
    };
    imgWrap.appendChild(img);
  } else {
    imgWrap.innerHTML = '<span class="pick-no-image">No Image</span>';
  }

  // Price & Rating row
  const statsRow = document.createElement("div");
  statsRow.className = "pick-stats";

  const priceEl = document.createElement("span");
  priceEl.className = "pick-price";
  const itemPrice = item.sale_price ?? item.price ?? item.target_sale_price;
  priceEl.textContent = formatMoney(itemPrice, item.currency || currency);

  const ratingEl = document.createElement("span");
  ratingEl.className = "pick-rating";
  const rawRating = item.rating ?? item.evaluate_rate;
  if (rawRating !== null && rawRating !== undefined && rawRating !== "") {
    ratingEl.textContent = `★ ${rawRating}`;
  } else {
    ratingEl.textContent = "★ New / Unrated";
  }

  statsRow.appendChild(priceEl);
  statsRow.appendChild(ratingEl);

  // Brief Description / Title
  const descEl = document.createElement("p");
  descEl.className = "pick-desc";
  descEl.textContent = item.title || "AliExpress Listing";
  descEl.title = item.title || "";

  // Direct Link Button
  const linkUrl = normalizeAffiliateUrl(
    item.affiliate_url || item.promotion_link || item.product_detail_url || item.url
  );
  const linkBtn = document.createElement("a");
  linkBtn.className = "pick-link-btn";
  linkBtn.href = linkUrl;
  linkBtn.target = "_blank";
  linkBtn.rel = "noopener noreferrer";
  linkBtn.textContent = "View on AliExpress →";

  container.appendChild(imgWrap);
  container.appendChild(statsRow);
  container.appendChild(descEl);
  container.appendChild(linkBtn);
}

function updateNotRightBox(data) {
  if (!notRightBox || !aeQueryLabel || !aeSearchLink) return;

  const source = data.source_product || {};
  const searchQuery =
    (Array.isArray(source.cleaned_queries) && source.cleaned_queries[0]) ||
    source.raw_title ||
    queryInput.value.trim() ||
    "";

  if (!searchQuery) {
    notRightBox.classList.add("hidden");
    return;
  }

  const aeUrl =
    data.aliexpress_search_url ||
    `https://www.aliexpress.com/wholesale?SearchText=${encodeURIComponent(searchQuery)}`;

  aeQueryLabel.textContent = searchQuery;
  aeSearchLink.href = aeUrl;
  notRightBox.classList.remove("hidden");
}

function renderResults(data) {
  const currency = data.currency || currencySelect.value || "AUD";
  const source = data.source_product || {};

  sourceTypeBadge.textContent =
    source.source_type === "url" ? "SCRAPED FROM URL" : "PRODUCT NAME SEARCH";
  matchedProductName.textContent = source.raw_title || queryInput.value.trim();

  if (source.price !== null && source.price !== undefined) {
    storePriceValue.textContent = formatMoney(source.price, source.currency || currency);
    storePriceBox.classList.remove("hidden");
  } else {
    storePriceBox.classList.add("hidden");
  }

  // Notes
  notesList.innerHTML = "";
  const notes = Array.isArray(data.notes) ? data.notes : [];
  if (notes.length > 0) {
    notes.forEach((note) => {
      const li = document.createElement("li");
      li.textContent = note;
      notesList.appendChild(li);
    });
    notesList.classList.remove("hidden");
  } else {
    notesList.classList.add("hidden");
  }

  renderPickCard(contentCheapest, data.cheapest, currency);
  renderPickCard(contentBestValue, data.best_value, currency);
  renderPickCard(contentHighestRated, data.highest_rated, currency);
  updateNotRightBox(data);

  homeView.classList.add("hidden");
  resultsView.classList.remove("hidden");
}

searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();

  const rawInput = queryInput.value.trim();
  if (!rawInput) {
    showError("Please enter a product URL or product name first.");
    queryInput.focus();
    return;
  }

  const currency = currencySelect.value || "AUD";
  const payload = isHttpUrl(rawInput)
    ? { url: rawInput, currency }
    : { product_name: rawInput, currency };

  setLoading(true);

  try {
    const response = await fetch(`${API_BASE_URL}/api/find-matches`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(data.detail || `Request failed with status ${response.status}`);
    }

    renderResults(data);
  } catch (err) {
    homeView.classList.remove("hidden");
    showError(
      err.message ||
        "Could not connect to the Dropship Destroyer backend. Make sure uvicorn is running."
    );
  } finally {
    setLoading(false);
  }
});

homeResetBtn.addEventListener("click", resetToHome);