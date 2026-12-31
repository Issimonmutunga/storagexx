// onexx planner: the run file, an AI planner (the visitor's own provider and key) and an on-device fallback.
//
// The run file is plain text a person (or a language model) can read, followed by a JSON
// block a machine can load. It carries a run from session to session and device to device.
// The AI reads the text part and answers with a plan; the engine validates every field of the
// plan (storagexx.discovery.plan.Plan) before running it, so a plan can steer the search but
// never touch the physics, the scoring or this page.

export const LIMITS = {
  f: [5, 160], durations: [0.5, 1, 2, 4], drive: [0.05, 4], bits: [6, 16],
};

const STATE_MARK = "---- machine-readable state (do not edit) ----";

const f2 = (v) => Number(v).toFixed(2);

export function describeSetup(r) {
  const ref = r.use_reference ? `, reference ${r.fr1} + ${r.fr2} Hz (drive ${f2(r.ref_drive)})` : ", no reference";
  return `waves ${r.f1} + ${r.f2} Hz, drive ${f2(r.drive)}, ${r.duration} s window, ${r.adc_bits}-bit detector${ref}`;
}

// ---------- run file -------------------------------------------------------------------------

export function runText(state) {
  const b = state.best;
  const env = state.env;
  const lines = [
    "onexx run file v1",
    `Continues: ${state.origin}`,
    `Environment (fixed): chi1 ${env.chi1}, chi2 ${env.chi2}, chi3 ${env.chi3}, detector noise ${env.noise_std}, chi2 drift +/-${Math.round(env.drift * 100)}% after calibration.`,
    "Score = worst-case precision in bits (calibrated or drifted, whichever is lower) - 0.5*log2(window s) - 0.1*log2(energy). Higher is better.",
    `This run so far: ${state.totals.sessions} device sessions, ${state.totals.setups} setups tested on devices, ${Math.round(state.totals.seconds / 60)} min of device compute, on top of ${state.base.setups} setups in the original run.`,
    "",
    `Best so far: score ${f2(b.fitness)}, ${f2(b.drift_bits)} bits under drift, ${f2(b.effective_bits)} bits calibrated.`,
    `  ${describeSetup(b)}.`,
    "",
    "Best score after each session (oldest first):",
    "  " + state.history.slice(-12).map((h) => `${f2(h.fitness)}${h.by === "device" ? "" : " (original run)"}`).join(", "),
    "",
    "Top setups: score | drift bits | bits | f1 f2 Hz | window s | drive | ADC bits | reference fr1 fr2 drive | readout MACs",
    ...state.rows.slice(0, 15).map((r) =>
      `  ${f2(r.fitness)} | ${f2(r.drift_bits)} | ${f2(r.effective_bits)} | ${r.f1} ${r.f2} | ${r.duration} | ${f2(r.drive)} | ${r.adc_bits} | ${r.use_reference ? `${r.fr1} ${r.fr2} ${f2(r.ref_drive)}` : "none"} | ${r.decoder_macs}`),
    "",
    "Previous plans and what they gained (newest last):",
    ...(state.plans.length ? state.plans.slice(-8).map((p, i) =>
      `  ${i + 1}. by ${p.by}: "${p.rationale}" -> score ${p.gained >= 0 ? "+" : ""}${f2(p.gained)}, ${p.setups} setups, focus ${p.focusText}`) : ["  none yet"]),
    "",
    `Search space: carriers ${LIMITS.f[0]}-${LIMITS.f[1]} Hz (integers, distinct, (f1+f2)*window whole); window ${LIMITS.durations.join("/")} s; drive ${LIMITS.drive.join("-")}; ADC ${LIMITS.bits.join("-")} bits; optional reference pair with its own carriers and drive.`,
  ];
  return lines.join("\n");
}

export function runFile(state) {
  return `${runText(state)}\n\n${STATE_MARK}\n${JSON.stringify(state)}\n`;
}

export function parseRunFile(text) {
  const i = text.indexOf(STATE_MARK);
  if (i < 0) throw new Error("This is not an onexx run file.");
  const state = JSON.parse(text.slice(i + STATE_MARK.length));
  if (state?.version !== 1 || !Array.isArray(state.rows) || !state.best) throw new Error("This run file is damaged or from another version.");
  return state;
}

// ---------- plans ----------------------------------------------------------------------------

export function focusText(f) {
  if (!f) return "everywhere";
  const ref = f.reference === "on" ? "with reference" : f.reference === "off" ? "no reference" : "reference optional";
  return `${f.f_min}-${f.f_max} Hz, ${f.durations.join("/")} s, drive ${f2(f.drive_min)}-${f2(f.drive_max)}, ${f.bits_min}-${f.bits_max} bits, ${ref}`;
}

// A sensible plan without a language model: refine around the best setups, and widen the
// search when recent sessions stopped gaining.
export function devicePlan(state) {
  const b = state.best;
  const stalled = state.plans.slice(-2).length === 2 && state.plans.slice(-2).every((p) => p.gained <= 1e-6);
  const span = stalled ? 60 : 25;
  const lo = Math.max(LIMITS.f[0], Math.min(b.f1, b.f2, b.use_reference ? Math.min(b.fr1, b.fr2) : 999) - span);
  const hi = Math.min(LIMITS.f[1], Math.max(b.f1, b.f2, b.use_reference ? Math.max(b.fr1, b.fr2) : 0) + span);
  const di = LIMITS.durations.indexOf(b.duration);
  return {
    rationale: stalled ? "Stuck. Looking wider." : "Polishing the best setup.",
    generations: 20,
    mutation_rate: stalled ? 0.5 : 0.3,
    population: 16,
    focus: {
      f_min: lo, f_max: hi,
      durations: LIMITS.durations.filter((_, i) => Math.abs(i - di) <= (stalled ? 2 : 1)),
      drive_min: Math.max(LIMITS.drive[0], b.drive / 2), drive_max: LIMITS.drive[1],
      bits_min: Math.max(LIMITS.bits[0], b.adc_bits - 2), bits_max: LIMITS.bits[1],
      reference: b.use_reference ? "on" : "any",
    },
    seeds: state.rows.slice(0, 4).map((r) => ({ ...r, drive: Math.min(4, r.drive * 1.05) })),
  };
}

const SYSTEM = `You plan one training session for onexx, a simulated wave-mixing multiplier. Two numbers ride on two waves through a nonlinear material; a detector reads their product. An evolutionary search tunes the setup on the visitor's own device. You cannot change the physics or the scoring; you decide where the search looks next.

Genes and hard limits:
- f1, f2: carrier frequencies, integer Hz, 5-160, distinct; (f1+f2)*duration must be a whole number.
- duration: listening window, one of 0.5, 1, 2, 4 seconds.
- drive: signal strength 0.05-4.
- adc_bits: detector resolution 6-16.
- use_reference: true/false. A reference pair (fr1, fr2, ref_drive) rides alongside to cancel drift; fr1, fr2 integer Hz 5-160, distinct from f1/f2, fr1+fr2 != f1+f2.

Reply with ONLY a JSON object:
{"rationale": "<one catchy sentence, at most 8 words, for a curious non-expert>",
 "generations": <5-40>, "mutation_rate": <0.05-0.9>, "population": <8-32>,
 "focus": {"f_min": <Hz>, "f_max": <Hz>, "durations": [<subset of 0.5,1,2,4>], "drive_min": <>, "drive_max": <>, "bits_min": <>, "bits_max": <>, "reference": "any"|"on"|"off"},
 "seeds": [<up to 6 complete setups: {"f1","f2","duration","drive","adc_bits","use_reference","fr1","fr2","ref_drive"}>]}

Strategy: build on the run file. Exploit near the best setups but change something that previous plans did not try. If the last plans gained nothing, explore a clearly different region. Keep the focus band at least 20 Hz wide.`;

// ---------- AI providers ------------------------------------------------------------------------
// Every provider below accepts calls straight from a browser (checked with CORS preflights), so a
// visitor's key goes only from their device to their provider. Most speak the OpenAI chat API;
// Anthropic and Gemini get small adapters.

export const PROVIDERS = {
  groq: { name: "Groq", kind: "openai", base: "https://api.groq.com/openai/v1", keys: "https://console.groq.com/keys",
    prefer: ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.1-8b-instant"] },
  openai: { name: "OpenAI", kind: "openai", base: "https://api.openai.com/v1", keys: "https://platform.openai.com/api-keys",
    prefer: ["gpt-5-mini", "gpt-4.1-mini", "gpt-4o-mini"], newParams: true },
  anthropic: { name: "Anthropic", kind: "anthropic", base: "https://api.anthropic.com/v1", keys: "https://console.anthropic.com/settings/keys",
    prefer: ["haiku", "sonnet"] },
  gemini: { name: "Google Gemini", kind: "gemini", base: "https://generativelanguage.googleapis.com/v1beta", keys: "https://aistudio.google.com/apikey",
    prefer: ["gemini-2.5-flash", "gemini-flash-latest", "flash"] },
  xai: { name: "xAI Grok", kind: "openai", base: "https://api.x.ai/v1", keys: "https://console.x.ai",
    prefer: ["grok-4-fast", "grok-3-mini", "grok-4", "grok"] },
  openrouter: { name: "OpenRouter", kind: "openai", base: "https://openrouter.ai/api/v1", keys: "https://openrouter.ai/keys",
    // Free models come and go; prefer large general ones, then any free one, then a cheap paid one.
    prefer: ["~z-ai/glm-latest:free", "google/gemma-4-31b-it:free", "nvidia/nemotron-3-ultra", "llama-3.3-70b-instruct:free", "gpt-oss-120b:free", ":free", "openai/gpt-4o-mini"] },
  mistral: { name: "Mistral", kind: "openai", base: "https://api.mistral.ai/v1", keys: "https://console.mistral.ai/api-keys",
    prefer: ["mistral-small-latest", "mistral-large-latest"] },
  deepseek: { name: "DeepSeek", kind: "openai", base: "https://api.deepseek.com", keys: "https://platform.deepseek.com/api_keys",
    prefer: ["deepseek-chat"], noList: true },
};

// Guess the provider from a key's prefix. "sk-" alone is ambiguous (OpenAI, DeepSeek): OpenAI.
export function detectProvider(key) {
  const k = String(key || "").trim();
  if (k.startsWith("gsk_")) return "groq";
  if (k.startsWith("sk-ant-")) return "anthropic";
  if (k.startsWith("sk-or-")) return "openrouter";
  if (k.startsWith("xai-")) return "xai";
  if (k.startsWith("AIza")) return "gemini";
  if (k.startsWith("sk-")) return "openai";
  return null;
}

function headersFor(p, key) {
  if (p.kind === "anthropic") return { "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" };
  if (p.kind === "gemini") return { "x-goog-api-key": key };
  return { Authorization: `Bearer ${key}` };
}

async function call(p, key, path, body) {
  let resp;
  try {
    resp = await fetch(p.base + path, {
      method: body ? "POST" : "GET",
      headers: { ...headersFor(p, key), ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw Object.assign(new Error(`${p.name} could not be reached.`), { code: "net", cause: err });
  }
  if (resp.status === 401 || resp.status === 403) throw Object.assign(new Error(`${p.name} did not accept this key.`), { code: "key" });
  if (resp.status === 429) throw Object.assign(new Error(`${p.name} is busy or out of quota.`), { code: "rate" });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw Object.assign(new Error(data?.error?.message || `${p.name} error ${resp.status}`), { code: "api", status: resp.status });
  return data;
}

const pickFrom = (ids, prefer) => {
  for (const want of prefer) {
    const exact = ids.find((id) => id === want || id === `models/${want}`);
    if (exact) return exact;
  }
  for (const want of prefer) {
    const loose = ids.find((id) => id.includes(want));
    if (loose) return loose;
  }
  return null;
};

export async function pickModel(provider, key, cached) {
  if (cached) return cached;
  const p = PROVIDERS[provider];
  if (p.noList) return p.prefer[0];
  const data = await call(p, key, "/models");
  const ids = (data.data || data.models || []).map((m) => m.id || m.name).filter(Boolean)
    .filter((id) => !/whisper|guard|tts|audio|image|embed|vision|realtime|transcribe|search|moderation|playai|orpheus|compound|dall|imagen|veo|aqa/i.test(id));
  const id = pickFrom(ids, p.prefer) || ids[0];
  if (!id) throw Object.assign(new Error(`${p.name} offered no usable model.`), { code: "api" });
  return id.replace(/^models\//, "");
}

// One chat turn with a system prompt, returning the reply text.
async function chat(p, key, model, system, messages, { json = true, temperature = 0.4 } = {}) {
  if (p.kind === "anthropic") {
    const data = await call(p, key, "/messages", { model, system, messages, max_tokens: 1600, temperature });
    return (data.content || []).map((c) => c.text || "").join("");
  }
  if (p.kind === "gemini") {
    const data = await call(p, key, `/models/${model}:generateContent`, {
      systemInstruction: { parts: [{ text: system }] },
      contents: messages.map((m) => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] })),
      generationConfig: { temperature, maxOutputTokens: 2048, ...(json ? { responseMimeType: "application/json" } : {}) },
    });
    return data.candidates?.[0]?.content?.parts?.map((x) => x.text || "").join("") || "";
  }
  const body = { model, messages: [{ role: "system", content: system }, ...messages] };
  if (p.newParams) body.max_completion_tokens = 4000; // newer OpenAI models: no max_tokens, fixed temperature
  else { body.max_tokens = 1600; body.temperature = temperature; }
  if (json) body.response_format = { type: "json_object" };
  try {
    const data = await call(p, key, "/chat/completions", body);
    return data.choices?.[0]?.message?.content || "";
  } catch (err) {
    if (err.code !== "api" || err.status !== 400 || !json) throw err;
    return chat(p, key, model, system, messages, { json: false, temperature }); // JSON mode refused: ask plainly
  }
}

// Models sometimes wrap JSON in code fences, add comments or trailing commas, or prose around
// it. Clean those up before parsing; throw a "parse" error if it still is not JSON.
function extractJson(text) {
  const attempts = [];
  let t = String(text).trim();
  attempts.push(t);
  t = t.replace(/^```(?:json)?\s*/i, "").replace(/```\s*$/, "");
  const a = t.indexOf("{"), b = t.lastIndexOf("}");
  if (a >= 0 && b > a) t = t.slice(a, b + 1);
  attempts.push(t);
  t = t.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"\\])\/\/[^\n]*/g, "$1") // comments
    .replace(/,\s*([}\]])/g, "$1") // trailing commas
    .replace(/\bNaN\b|\bInfinity\b/g, "null");
  attempts.push(t);
  let last;
  for (const x of attempts) {
    try { return JSON.parse(x); } catch (err) { last = err; }
  }
  const err = new Error(`The plan was unreadable (${last?.message ?? "no JSON"}).`);
  err.code = "parse";
  throw err;
}

export async function aiPlan(provider, key, model, state) {
  const p = PROVIDERS[provider];
  const messages = [{ role: "user", content: `Here is the run file. Plan the next session.\n\n${runText(state)}` }];
  let reply = await chat(p, key, model, SYSTEM, messages);
  try {
    return extractJson(reply);
  } catch (err) {
    if (err.code !== "parse") throw err;
    // One repair round: show the model its reply and the parser's complaint.
    messages.push({ role: "assistant", content: reply },
      { role: "user", content: `That was not valid JSON (${err.message}). Reply again with only the corrected JSON object: no comments, no trailing commas, no text outside it.` });
    reply = await chat(p, key, model, SYSTEM, messages, { temperature: 0.1 });
    return extractJson(reply);
  }
}
