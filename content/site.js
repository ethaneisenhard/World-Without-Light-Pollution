const SITE_BRAND = {
  name: "World Without Light Pollution",
  tagline: "Reclaim the night sky."
};
const SITE_NAV = [
  { id: "home", label: "Home", path: "/" },
  { id: "what-is-light-pollution", label: "Night light", path: "/what-is-light-pollution" },
  { id: "lumens", label: "Lumens", path: "/lumens" },
  { id: "myths", label: "What we hear", path: "/myths" },
  { id: "impacts", label: "Health & wildlife", path: "/impacts" },
  { id: "petition", label: "Petition", path: "/petition" },
  { id: "maps", label: "Maps", path: "/maps" },
  { id: "resources", label: "For your street", path: "/resources" },
  { id: "email-your-county", label: "Email your county", path: "/email-your-county" },
  { id: "about", label: "About", path: "/about" },
  { id: "contact", label: "Contact", path: "/contact" }
];
const SITE_HEADER_NAV = [
  { id: "what-is-light-pollution", label: "Night light", path: "/what-is-light-pollution" },
  { id: "petition", label: "Petition", path: "/petition" }
];
const SITE_RESOURCES_NAV = [
  { id: "lumens", label: "Lumen education", path: "/lumens" },
  { id: "myths", label: "What we hear", path: "/myths" },
  { id: "impacts", label: "Health & wildlife", path: "/impacts" },
  { id: "maps", label: "Maps", path: "/maps" },
  { id: "resources", label: "For your street", path: "/resources" },
  { id: "email-your-county", label: "Email your county", path: "/email-your-county" }
];
const SITE_FOOTER_GROUPS = [
  {
    title: "Learn",
    items: [
      { id: "what-is-light-pollution", label: "Night light", path: "/what-is-light-pollution" },
      { id: "lumens", label: "Lumens", path: "/lumens" },
      { id: "myths", label: "What we hear", path: "/myths" },
      { id: "impacts", label: "Health & wildlife", path: "/impacts" }
    ]
  },
  {
    title: "Your street",
    items: [
      { id: "petition", label: "Petition", path: "/petition" },
      { id: "maps", label: "Maps", path: "/maps" },
      { id: "resources", label: "For your street", path: "/resources" },
      { id: "email-your-county", label: "Email your county", path: "/email-your-county" }
    ]
  },
  {
    title: "With us",
    items: [
      { id: "about", label: "About", path: "/about" },
      { id: "contact", label: "Contact", path: "/contact" }
    ]
  }
];
const SITE_AUTH_NAV = {
  login: { label: "Sign in", path: "/login" },
  account: { label: "Account", path: "/account" }
};
function matchSitePage(pathname) {
  const path = pathname.replace(/\/+$/, "") || "/";
  const byPath = {
    "/": "home",
    "/about": "about",
    "/contact": "contact",
    "/what-is-light-pollution": "what-is-light-pollution",
    "/lumens": "lumens",
    "/myths": "myths",
    "/impacts": "impacts",
    "/petition": "petition",
    "/maps": "maps",
    "/resources": "resources",
    "/email-your-county": "email-your-county"
  };
  return byPath[path] ?? null;
}
function pageTitle(page, brand = SITE_BRAND) {
  if (page === "home") return `${brand.name} \u2014 ${brand.tagline}`;
  const item = SITE_NAV.find((n) => n.id === page);
  return `${item?.label ?? page} \xB7 ${brand.name}`;
}
function isActiveNav(item, page) {
  return item.id === page;
}
export {
  SITE_AUTH_NAV,
  SITE_BRAND,
  SITE_FOOTER_GROUPS,
  SITE_HEADER_NAV,
  SITE_NAV,
  SITE_RESOURCES_NAV,
  isActiveNav,
  matchSitePage,
  pageTitle
};
