export type Contact = { name: string; company: string; role: string };
export type Pick = Contact & {score: number; reason: string};
export type Snapshot = {total: number; evaluated: number; label: string; picks: Pick[]; model: string; enabled: boolean};
export type Result = {state: Snapshot} | {error: string};
export interface Desktop {
  status(): Promise<Result>;
  importCsv(): Promise<Result>;
  evaluate(thesis: string): Promise<Result>;
}
