import React, { useSyncExternalStore } from "react";
import { FlaskConical } from "lucide-react";
import { subscribe, demoSources } from "./api/source";
import "./demo.css";
const sections = {
  caseStudy: "Case study",
  summary: "Overview",
  alerts: "Overview",
  feed: "Live feed",
  graph: "Network",
  account: "Accounts",
  investigate: "Investigator",
  cryptoFlows: "Crypto bridge",
  falsePositives: "Review lab",
  feedback: "Review lab",
  metrics: "Performance",
};
// `source` is an endpoint name, a list of them, or true for known demo rows
export function useDemo(source) {
  const demo = useSyncExternalStore(subscribe, demoSources);
  return source === true || [source].flat().some((name) => demo.includes(name));
}
export function DemoTag({ show }) {
  return show ? (
    <span className="demoTag" title="Sample data, not from the backend">
      Demo data
    </span>
  ) : null;
}
export function DemoStatus() {
  const demo = useSyncExternalStore(subscribe, demoSources);
  const names = [...new Set(demo.map((name) => sections[name]))];
  return (
    <span role="status" className="demoStatus">
      {names.length > 0 && (
        <b>
          <FlaskConical /> Demo data:{" "}
          {names.length > 3 ? names.length + " sections" : names.join(", ")}
        </b>
      )}
    </span>
  );
}
