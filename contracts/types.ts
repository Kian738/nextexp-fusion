// THE CONTRACT between backend (nextexp/) and frontend (web/). Copy into web/src/api/types.ts.
// Changing this file = PR labelled `contract`, reviewed by the other side.
// Units are in field names. Base URL: VITE_API_URL (default http://localhost:8000). All JSON.

export type Wavelength = 351 | 527 | 1053;            // nm; budget 1.0 / 1.5 / 2.0 MJ
export type Material = "Be" | "Al" | "C" | "W";       // GET /api/materials for densities etc.
export type Source = "llm" | "bo" | "human" | "random";

export interface Layer { material: Material; thickness_um: number }   // ablator layers, INNER -> OUTER

export interface Pulse { t_ns: number[]; P_TW: number[] }           // piecewise linear, starts/ends at P=0, 0..15 ns

export interface Design {
  id?: string;                 // assigned by server if missing
  wavelength_nm: Wavelength;
  dt_radius_um: number;        // solid cryogenic DT sphere radius
  layers: Layer[];
  pulse: Pulse;
  source: Source;
  rationale?: string;          // plain-language "why" (LLM or human)
  hypothesis_id?: string;
}

export interface Issue { field: string; rule: string; msg: string }
export interface Validation {
  ok: boolean; energy_MJ: number; peak_TW: number;
  errors: Issue[];             // ok === errors.length === 0  -> Run button enabled
  warnings: Issue[];           // physically questionable but allowed
}

export type RunStatus = "queued" | "running" | "done" | "failed" | "invalid";
export interface Run {
  id: string; design_id: string; design: Design; campaign_id?: string;
  status: RunStatus;
  progress?: number;           // 0..1 while running (sim time / end time)
  rhoR_gcm2?: number;          // THE SCORE: max over t,R of volume-averaged rho*R
  t_peak_ns?: number; R_peak_um?: number;
  laser_MJ_reported?: number;  // energy MULTI reports (scoring uses this)
  absorbed_frac?: number;
  runtime_s?: number;
  error?: string;              // when failed/invalid
  created_at: string;          // ISO
}

export interface Profiles {    // GET /api/runs/{id}/profiles (downsampled, ~100 times x ~100 cells)
  t_ns: number[];              // [nt]
  r_um: number[][];            // [nt][nc] Lagrangian cell-centre radius (cells fixed to mass -> r-t flow diagram)
  rho_gcc: number[][];         // [nt][nc]
  Te_keV: number[][];          // [nt][nc]
  material_idx: number[];      // [nc] 0 = DT, k = layers[k-1]
  rhoR_t: number[];            // [nt] score curve; max = Run.rhoR_gcm2
  laser_TW: number[];          // [nt] delivered power at t_ns
}

export interface Hypothesis { text: string; wavelength_nm: Wavelength; n?: number }   // POST /api/hypotheses -> {id, designs: Design[]} (not yet run)

export interface ChatMessage { role: "user" | "assistant"; content: string }
export interface ChatRequest { question: string; history?: ChatMessage[] }   // question <=2000 chars, last 8 history msgs used
export interface ChatResponse { answer: string }

export type Strategy = "bo" | "random" | "llm+bo";
export interface Campaign {
  id: string; wavelength_nm: Wavelength; strategy: Strategy; budget: number;
  status: "running" | "done" | "stopped";
  run_ids: string[];
  best_so_far: number[];       // rhoR after each completed run
  best_run_id?: string;
}

export interface PlanItem {
  kind: "variation" | "design";
  args: Record<string, unknown>;   // variation edit (factors) or the raw LLM design
  design?: Design;                 // resolved, rule-checked design that will run
  valid: boolean; reason?: string | null;
}
export interface Plan {            // POST /api/agent {mode:"plan"} -> 202 {plan_id}; emitted as Event "plan"
  plan_id: string; text: string; wavelength_nm: Wavelength;
  items: PlanItem[]; n_runs: number; est_seconds: number;
  hypothesis?: string | null;      // the LLM's final message
  status: "planned" | "running" | "done";
  verdict?: string | null;         // set after approve: 2-3 sentences, rhoR deltas vs current best
}

export type Event =            // GET /api/events  (Server-Sent Events, `data:` = JSON of this)
  | { type: "run"; payload: Run }
  | { type: "campaign"; payload: Campaign }
  | { type: "plan"; payload: Plan }
  | { type: "log"; payload: { level: "info" | "warn" | "error"; msg: string; ts: string } };

// Endpoints
// GET  /api/health                      -> {ok: true, mock: boolean, multi: boolean}
// GET  /api/rules                       -> rules doc (budgets, limits, materials, objective text)
// GET  /api/materials                   -> Record<Material, {rho, Z, A, table}>
// POST /api/validate      Design        -> Validation       (fast, <50 ms; call on every edit, debounce 150 ms)
// POST /api/runs          Design        -> Run              (422 + Validation if invalid)
// GET  /api/runs?campaign_id=&wavelength_nm= -> Run[]       (newest first)
// GET  /api/runs/{id}                   -> Run
// GET  /api/runs/{id}/profiles          -> Profiles         (404 until done)
// POST /api/hypotheses    Hypothesis    -> {id: string, designs: Design[]}
// POST /api/chat          ChatRequest   -> ChatResponse    (400 empty question, 503 no OpenAI key)
// POST /api/agent         {text, wavelength_nm, mode?: "plan"} -> 202 (plan mode: {plan_id}; nothing launches)
// GET  /api/agent/plan/{id}             -> Plan             (404 until planned)
// POST /api/agent/approve {plan_id}     -> 202; launches the stored items, then sets Plan.verdict (409 unless "planned")
// POST /api/campaigns     {wavelength_nm, strategy, budget} -> Campaign
// GET  /api/campaigns                   -> Campaign[]
// GET  /api/campaigns/{id}              -> Campaign
// POST /api/campaigns/{id}/stop         -> Campaign
// GET  /api/events                      -> SSE stream of Event
// Errors: {error: string, detail?: any} with 4xx/5xx.
