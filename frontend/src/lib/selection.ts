export type Selection =
  | { kind: "model"; runtime: string; name: string }
  | { kind: "work"; id: string }
  | { kind: "runtime"; name: string }
  | { kind: "processes" };
