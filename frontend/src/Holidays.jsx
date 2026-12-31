import React, { useEffect, useState } from "react";
import { Form, Space } from "antd";
import axios from "axios";
import dayjs from "dayjs";
import { Button, DatePicker, Empty, NumberField, PageTitle, Panel, Popup, Quiet, Select, Table, Tag, TextField, confirm, error, problem, success } from "./parts.jsx";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((label, at) => ({ value: at + 1, label }));
const KINDS = { holiday: ["Holiday", "red"], half_day: ["Half day", "gold"], working_day: ["Working day", "green"] };
const kindChoices = Object.entries(KINDS).map(([value, [label]]) => ({ value, label }));

// The Holidays screen: the calendars of the app and the special days of a year. Ready-made, do not rebuild.
export default function Holidays() {
  const [calendars, setCalendars] = useState(null);
  const [name, setName] = useState(null);
  const [year, setYear] = useState(dayjs().year());
  const [days, setDays] = useState(null);
  const [adding, setAdding] = useState(false);
  const [form] = Form.useForm();
  const address = `/api/calendars/${encodeURIComponent(name)}/days`;
  const loadCalendars = (pick) => axios.get("/api/calendars").then((answer) => {
    setCalendars(answer.data.calendars);
    setName((now) => pick || now || answer.data.calendars[0]?.name || null);
  });
  const loadDays = () => name && axios.get(address, { params: { year } }).then((answer) => setDays(answer.data.days));
  useEffect(() => { loadCalendars(); }, []);
  useEffect(() => { loadDays(); }, [name, year]);

  const send = (request, done) => request.then(() => { success(done); return true; }, (failed) => { error(problem(failed)); });
  const addCalendar = (values) => send(axios.post("/api/calendars", values), "Calendar added.").then((ok) => {
    if (ok) { setAdding(false); loadCalendars(values.name); }
  });
  const addDay = ({ day, ...rest }) => send(axios.put(address, { day: day.format("YYYY-MM-DD"), ...rest }), "Day saved.").then((ok) => {
    if (ok) { form.resetFields(); setYear(day.year()); loadDays(); }
  });
  const removeDay = (one) => confirm(`Remove ${dayjs(one.day).format("DD MMM YYYY")}?`,
    () => send(axios.delete(`${address}/${one.day}`), "Day removed.").then(loadDays), "It becomes an ordinary day again.");

  const current = calendars?.find((one) => one.name === name);
  const weekend = current?.weekend_days.map((day) => WEEKDAYS[day - 1].label).join(" and ");
  const columns = [
    { title: "Day", dataIndex: "day", width: 240, render: (day) => <>{dayjs(day).format("DD MMM YYYY")} <Quiet>{dayjs(day).format("dddd")}</Quiet></> },
    { title: "Kind", dataIndex: "kind", width: 160, render: (kind) => <Tag color={KINDS[kind][1]}>{KINDS[kind][0]}</Tag> },
    { title: "Name", dataIndex: "label" },
    { title: "", align: "right", render: (_, one) => <Button type="link" danger onClick={() => removeDay(one)}>Remove</Button> },
  ];
  return (
    <>
      <PageTitle title="Holidays" note="The days that are not ordinary: holidays, half days, and weekend days that are worked.">
        <Button type="primary" onClick={() => setAdding(true)}>Add calendar</Button>
      </PageTitle>
      {calendars && !current ? <Panel><Empty text="No calendar yet. Add one to keep its holidays." /></Panel> : current && (
        <Panel flush>
          <Space wrap style={{ padding: "16px 20px" }}>
            <Select allowClear={false} value={name} onChange={setName} options={calendars.map((one) => ({ value: one.name, label: one.name }))} />
            <NumberField style={{ width: 100 }} min={1900} max={2200} value={year} onChange={(value) => value && setYear(value)} />
            <Quiet>Weekend: {weekend || "none"}{current.description ? ` · ${current.description}` : ""}</Quiet>
          </Space>
          <Form form={form} layout="inline" onFinish={addDay} initialValues={{ kind: "holiday" }} style={{ padding: "0 20px 16px", rowGap: 8 }}>
            <Form.Item name="day" rules={[{ required: true, message: "Pick a day." }]}><DatePicker placeholder="Day" /></Form.Item>
            <Form.Item name="kind"><Select allowClear={false} options={kindChoices} style={{ width: 150 }} /></Form.Item>
            <Form.Item name="label"><TextField placeholder="Name, for example Republic Day" style={{ width: 280 }} /></Form.Item>
            <Button htmlType="submit">Add day</Button>
          </Form>
          <Table rows={days} rowKey="day" columns={columns} empty={`No special day in ${year}.`} />
        </Panel>
      )}
      <Popup title="Add calendar" open={adding} onClose={() => setAdding(false)}>
        <Form layout="vertical" onFinish={addCalendar} initialValues={{ weekend_days: [6, 7] }}>
          <Form.Item name="name" label="Name" rules={[{ required: true, message: "Please fill this in." }]}><TextField autoFocus placeholder="For example India" /></Form.Item>
          <Form.Item name="weekend_days" label="Weekend days"><Select mode="multiple" options={WEEKDAYS} style={{ width: "100%" }} /></Form.Item>
          <Form.Item name="description" label="Note"><TextField /></Form.Item>
          <Button type="primary" htmlType="submit" block>Add calendar</Button>
        </Form>
      </Popup>
    </>
  );
}
