import { Navigate, NavLink, Outlet, useLocation } from "react-router-dom";

type LandTransportTab = Readonly<{ path: string; label: string }>;

/** Shows the shared Land Transport tabs and their selected view. */
export function LandTransportLayout({
  tabs,
}: Readonly<{ tabs: readonly LandTransportTab[] }>) {
  return (
    <>
      <nav className="subnav" aria-label="Land Transport views">
        {tabs.map(({ path, label }) => (
          <NavLink key={path} to={path} end>{label}</NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  );
}

/** Redirects a bookmarked view without dropping its query or fragment. */
export function LandTransportRedirect({
  pathname,
}: Readonly<{ pathname: string }>) {
  const { search, hash } = useLocation();
  return <Navigate to={{ pathname, search, hash }} replace />;
}
