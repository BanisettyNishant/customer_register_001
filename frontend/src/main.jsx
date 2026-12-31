import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Alert, ConfigProvider, Form, Typography } from "antd";
import { ArrowRightOutlined, AuditOutlined, BankOutlined, CalendarOutlined, ConsoleSqlOutlined, DashboardOutlined, HomeOutlined, TeamOutlined, UnorderedListOutlined } from "@ant-design/icons";
import axios from "axios";
import "@fontsource/roboto/400.css";
import "@fontsource/roboto/500.css";
import { BRAND, THEME, thin } from "./brand.js";
import { Button, Loading, PageTitle, Panel, Quiet, Tag, TextField, nameOf, problem } from "./parts.jsx";
import Shell from "./Shell.jsx";
import Accounts, { Months } from "./Accounts.jsx";
import Users from "./Users.jsx";
import Audit from "./Audit.jsx";
import Holidays from "./Holidays.jsx";
import Lists from "./Lists.jsx";
import Dashboards from "./Dashboards.jsx";

const Explorer = React.lazy(() => import("./Explorer.jsx")); // with its editor, fetched only when the screen is opened

// Login, the change of password, the frame with the menu and the home page are ready. Do not rebuild them.
// The one list of screens. A new screen: one line here, and one line with the same name in SCREENS of
// backend/app/access.py, which also gives the title. The menu and the home page show a user only the screens the user may open.
// Optional on a line:  group: "Data"  puts screens that follow each other under one heading in the menu;
// figure: () => axios.get("/api/...").then((answer) => `${answer.data.count} waiting`)  shows one live figure on the home card.
// Inside a screen, `me.actions` lists the actions this user may do: show a button only when its action is in it.
const SCREENS = [
  { name: "accounts", icon: <BankOutlined />, about: "Load the monthly account files, see every version and look at its rows.", part: Accounts },
  // Shows only when DASHBOARDS in backend/app/access.py names a table.
  { name: "dashboards", icon: <DashboardOutlined />, about: "Your own pages of figures and charts, built by choosing. Share a page with a role.", part: Dashboards },
  // Shows only when EXPLORER in backend/app/access.py names a table.
  { name: "explorer", icon: <ConsoleSqlOutlined />, about: "Write a query over the app's tables and see the rows.", part: Explorer },
  { name: "users", icon: <TeamOutlined />, about: "Who can log in, their roles, and the screens a role may open.", part: Users, group: "Admin",
    figure: () => axios.get("/api/users").then((answer) => `${answer.data.users.length} in all`) },
  { name: "audit", icon: <AuditOutlined />, about: "Who did what and when: every change, download and login.", part: Audit, group: "Admin" },
  // Shows only when CALENDARS in backend/app/access.py is switched on.
  { name: "holidays", icon: <CalendarOutlined />, about: "The calendars of the app: holidays, half days and worked weekend days.", part: Holidays, group: "Admin" },
  // Shows only when LISTS in backend/app/access.py names a list.
  { name: "lists", icon: <UnorderedListOutlined />, about: "The lists of allowed values: add a value, change a label, switch a value off or on.", part: Lists, group: "Admin" },
];

// A small form on the right, the brand on the left: the login and the change of password.
function Entry({ app, title, note, fields, button, send, onDone, onBack }) {
  const [wrong, setWrong] = useState(null);
  const submit = (values) => send(values).then(onDone).catch((failed) => setWrong(problem(failed)));
  const glow = (at, colour) => `radial-gradient(circle at ${at}, ${colour}, transparent 45%)`;
  return (
    <div style={{ minHeight: "100vh", display: "flex", fontFamily: THEME.token.fontFamily }}>
      <div style={{ flex: 1, minWidth: 0, color: "#fff", padding: 56, display: "flex", flexDirection: "column", justifyContent: "space-between",
                    background: `${glow("15% 10%", thin(BRAND.primary, 0.45))}, ${glow("90% 95%", thin(BRAND.glow, 0.25))}, ${BRAND.rail}` }}>
        <img src={BRAND.logoOnDark} alt={BRAND.name} style={{ height: 48, alignSelf: "flex-start" }} />
        <div style={{ alignSelf: "center", width: "min(640px, 100%)" }}>
          <div style={{ fontSize: 72, lineHeight: 1.1, fontWeight: 500, letterSpacing: -1.5, textTransform: "capitalize" }}>{app}</div>
          <div style={{ fontSize: 18, color: BRAND.railText, marginTop: 16 }}>Your data, checked, versioned and ready to use.</div>
        </div>
        <div style={{ fontSize: 12, color: BRAND.railText }}>Built on Wekalp</div>
      </div>
      <div style={{ flex: "0 0 480px", boxSizing: "border-box", display: "flex", alignItems: "center", justifyContent: "center", background: "#fff", padding: 32 }}>
        <div style={{ width: 360 }}>
          <Typography.Title level={2} style={{ margin: 0, fontWeight: 600 }}>{title}</Typography.Title>
          <Quiet style={{ display: "block", margin: "8px 0 32px" }}>{note}</Quiet>
          <Form layout="vertical" requiredMark={false} onFinish={submit}>
            {fields.map(([name, label, secret], index) => (
              <Form.Item key={name} name={name} label={label} rules={[{ required: true, message: "Please fill this in." }]}>
                <TextField size="large" secret={secret} autoFocus={index === 0} allowClear={false} />
              </Form.Item>
            ))}
            {wrong && <Alert type="error" showIcon title={wrong} style={{ marginBottom: 20 }} />}
            <Button type="primary" size="large" htmlType="submit" block>{button}</Button>
            {onBack && <Button type="link" block onClick={onBack} style={{ marginTop: 8 }}>Back</Button>}
          </Form>
        </div>
      </div>
    </div>
  );
}

const Login = (props) => (
  <Entry {...props} title="Log in" note="Welcome back. Enter your details to continue." button="Log in" send={(values) => axios.post("/api/login", values)}
         fields={[["user_name", "User name"], ["password", "Password", true]]} />
);

const NewPassword = (props) => (
  <Entry {...props} title="Choose a new password" button="Save" send={(values) => axios.post("/api/change-password", values)}
         fields={[["old_password", "Current password", true], ["new_password", "New password", true]]} />
);

// One live figure of a screen on its home card, when the screen's line gives a `figure`.
function Figure({ ask }) {
  const [text, setText] = useState(null);
  useEffect(() => { ask().then(setText, () => {}); }, []);
  return text ? <Tag color="blue" style={{ float: "right", fontWeight: 500 }}>{text}</Tag> : null;
}

// The first page after login: one card for every screen the user may open.
const Home = ({ me, screens, onOpen }) => (
  <>
    <PageTitle title={`Welcome, ${nameOf(me)}`} note={screens.length ? "Where would you like to go?" : "No screen is open to you yet. Ask an admin for a role."} />
    {me.screens.accounts && <Months onOpen={onOpen} />}
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 360px))", gap: 24 }}>
      {screens.map((one) => (
        <Panel key={one.name} hoverable style={{ marginBottom: 0 }} onClick={() => onOpen(one.name)}>
          {one.figure && <Figure ask={one.figure} />}
          <div style={{ width: 44, height: 44, borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20,
                        color: BRAND.primary, background: thin(BRAND.primary, 0.1), marginBottom: 16 }}>{one.icon}</div>
          <div style={{ fontSize: 16, fontWeight: 500, marginBottom: 4 }}>{one.label}</div>
          <Quiet style={{ display: "block", minHeight: 44 }}>{one.about}</Quiet>
          <div style={{ color: BRAND.primary, fontWeight: 500, marginTop: 12 }}>Open <ArrowRightOutlined style={{ fontSize: 12 }} /></div>
        </Panel>
      ))}
    </div>
  </>
);

function App() {
  const [me, setMe] = useState(undefined); // undefined: not known yet. null: nobody is logged in.
  const [app, setApp] = useState("");
  const [core, setCore] = useState("");
  // The open screen lives in the address (#<screen name>), so a reload, the back button and a link keep the user on it.
  // What stands after the name (#accounts/2026-12/2) goes to the screen as `path`: what is open inside it.
  const inAddress = () => window.location.hash.slice(1) || "home";
  const [address, setScreen] = useState(inAddress);
  const [screen, ...path] = address.split("/");
  const go = (name, replace) => {
    window.history[replace ? "replaceState" : "pushState"](null, "", name === "home" ? window.location.pathname : `#${name}`);
    setScreen(name);
  };
  const load = () => axios.get("/api/me").then((answer) => setMe(answer.data)).catch(() => setMe(null));
  useEffect(() => {
    load();
    axios.get("/api/health").then((answer) => {
      const name = BRAND.name || answer.data.solution.replaceAll("_", " "); // "loan_book" shows as "Loan book"
      setApp(name);
      setCore(answer.data.core_version);
      document.title = name.charAt(0).toUpperCase() + name.slice(1);
    });
    const follow = () => setScreen(inAddress());
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
  }, []);
  const open = SCREENS.filter((one) => me?.screens[one.name]).map((one) => ({ ...one, label: me.screens[one.name] }));
  useEffect(() => {  // an address of a screen this user may not open goes to Home
    if (me && !["home", "password"].includes(screen) && !open.some((one) => one.name === screen)) go("home", true);
  });

  if (me === undefined) return <Loading />;
  if (me === null) return <Login app={app} onDone={load} />;
  if (me.must_change_password) return <NewPassword app={app} note="Before you start, choose your own password." onDone={load} />;
  if (screen === "password") return <NewPassword app={app} note="It ends your other logins." onBack={() => go("home", true)} onDone={() => { go("home", true); load(); }} />;

  const Part = open.find((one) => one.name === screen)?.part || Home;
  return (
    <Shell title={app} core={core} me={me} entries={[{ name: "home", label: "Home", icon: <HomeOutlined /> }, ...open]} current={screen} onOpen={go}
           onPassword={() => setScreen("password")} onLogout={() => axios.post("/api/logout").then(() => { go("home", true); setMe(null); })}>
      <React.Suspense fallback={<Loading />}><Part me={me} screens={open} path={path} onOpen={go} /></React.Suspense>
    </Shell>
  );
}

const look = (children) => <ConfigProvider theme={THEME}>{children}</ConfigProvider>;
ConfigProvider.config({ holderRender: look }); // so messages and confirms follow the theme too
createRoot(document.getElementById("root")).render(look(<App />));
