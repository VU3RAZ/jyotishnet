// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { LlmInfo, LlmSettings, LlmTest, llmSettings } from "@/lib/api";
import { N, t } from "@/lib/i18n";

/** The model that writes readings, as last saved here: the views show it at once, without
 * waiting for their next request. */
let live: LlmInfo | null = null;
const listeners = new Set<() => void>();
function setLive(v: LlmInfo) { live = v; listeners.forEach((f) => f()); }
export function useLiveLlm(): LlmInfo | null {
  return useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f); }; }, () => live, () => null);
}
export const OPEN_EVENT = "jyotishnet:model-settings";
export const openModelSettings = () => window.dispatchEvent(new Event(OPEN_EVENT));

/** Common OpenAI-compatible addresses, offered as suggestions. */
const SERVICES = [
  { url: "http://localhost:11434/v1", label: "Ollama (this computer)" },
  { url: "http://localhost:1234/v1", label: "LM Studio (this computer)" },
  { url: "https://api.openai.com/v1", label: "OpenAI" },
  { url: "https://api.anthropic.com/v1/", label: "Anthropic" },
  { url: "https://openrouter.ai/api/v1", label: "OpenRouter" },
];

const KEY_STATE: Record<LlmSettings["key"], string> = {
  none: N("No key set."),
  session: N("A key is set until the program closes."),
  remembered: N("A key is saved on this computer, encrypted for your Windows account."),
  environment: N("The key comes from JYOTISHNET_LLM_KEY."),
};

/** The "Model" dialog: which OpenAI-compatible server writes the readings, its model, the
 * key (sent, never shown again) and the wait. */
export function ModelSettings() {
  const ref = useRef<HTMLDialogElement>(null);
  const [s, setS] = useState<LlmSettings | null>(null);
  const [url, setUrl] = useState("");
  const [model, setModel] = useState("");
  const [timeout, setTimeoutS] = useState("");
  const [key, setKey] = useState("");
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [test, setTest] = useState<LlmTest | null>(null);

  function fill(v: LlmSettings) {
    setS(v); setLive(v.active);
    setUrl(v.url ?? ""); setModel(v.model ?? ""); setTimeoutS(v.timeout ? String(v.timeout) : ""); setKey("");
  }

  async function open() {
    setError(null); setSaved(false); setTest(null);
    try { fill(await llmSettings.get()); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    ref.current?.showModal();
  }

  useEffect(() => {
    window.addEventListener(OPEN_EVENT, open);
    return () => window.removeEventListener(OPEN_EVENT, open);
  });

  async function run(f: () => Promise<LlmSettings>) {
    setBusy(true); setError(null); setSaved(false); setTest(null);
    try { fill(await f()); setSaved(true); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }

  const save = () => run(() => llmSettings.save({
    url: url.trim() || null, model: model.trim() || null, timeout: timeout ? Number(timeout) : null,
    key_action: key.trim() ? "set" : "keep", ...(key.trim() ? { key: key.trim() } : {}), remember,
  }));

  async function check() {
    setBusy(true); setError(null); setTest(null);
    try { setTest(await llmSettings.test()); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }

  const locked = (f: LlmSettings["locked"][number]) => !s?.editable || (s?.locked.includes(f) ?? false);
  const dirty = s && (url !== (s.url ?? "") || model !== (s.model ?? "") || timeout !== (s.timeout ? String(s.timeout) : "") || key !== "");

  return (
    <>
      <button type="button" className="about-open model-open" onClick={open}>{t("Model")}</button>
      <dialog ref={ref} className="about model-settings" aria-labelledby="model-h"
        onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
        <form className="about-body" onSubmit={(e) => { e.preventDefault(); if (!busy) save(); }}>
          <h2 id="model-h">{t("Model for readings")}</h2>
          <p className="muted small">
            {t("Readings in prose are written by a language model on any server that speaks the OpenAI chat API: one on this computer or your network, or a hosted service. It receives the matched results and verse numbers, never the name or birth details. The verse cards work without it.")}
          </p>
          {s && !s.editable && (
            <p className="disclaimer">{t("Here the model is set by the environment of the API (JYOTISHNET_LLM_URL, _MODEL, _KEY); this dialog can only show it.")}</p>
          )}
          {s && s.editable && s.locked.length > 0 && (
            <p className="muted small">{t("Fields set by an environment variable are locked: {names}.", { names: s.locked.join(", ") })}</p>
          )}

          <label className="ms-field">
            <span>{t("Server address")}</span>
            <input type="url" list="ms-services" value={url} disabled={locked("url")} spellCheck={false}
              placeholder={s?.default_url ?? ""} onChange={(e) => setUrl(e.target.value)} />
            <datalist id="ms-services">{SERVICES.map((x) => <option key={x.url} value={x.url}>{x.label}</option>)}</datalist>
            <span className="muted small">{t("Empty: the default, {url}.", { url: s?.default_url ?? "" })}</span>
          </label>

          <label className="ms-field">
            <span>{t("Model name")}</span>
            <input type="text" list="ms-models" value={model} disabled={locked("model")} spellCheck={false}
              placeholder={t("the server's own model")} onChange={(e) => setModel(e.target.value)} />
            <datalist id="ms-models">{(test?.models ?? []).map((m) => <option key={m} value={m} />)}</datalist>
            <span className="muted small">{t("Hosted services need one (for example gpt-5 or claude-sonnet-5-5); a local server with one model does not.")}</span>
          </label>

          <label className="ms-field">
            <span>{t("API key")}</span>
            <input type="password" value={key} disabled={locked("key")} autoComplete="off" spellCheck={false}
              placeholder={s && s.key !== "none" ? t("unchanged") : t("none")} onChange={(e) => setKey(e.target.value)} />
            <span className="muted small">
              {s && t(KEY_STATE[s.key])} {t("A key you type is never shown again; changing the address clears it.")}
            </span>
          </label>
          {s?.can_remember && key && (
            <label className="ms-check">
              <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
              {" "}{t("Remember the key on this computer (encrypted for your Windows account)")}
            </label>
          )}

          <label className="ms-field ms-short">
            <span>{t("Wait for the model (seconds)")}</span>
            <input type="number" min={10} max={3600} step={10} value={timeout} disabled={locked("timeout")}
              placeholder={String(s?.default_timeout ?? 600)} onChange={(e) => setTimeoutS(e.target.value)} />
          </label>

          {s && (
            <p className="muted small">
              {t("Now in use: {endpoint}", { endpoint: s.active.endpoint })}{s.active.model ? `, ${s.active.model}` : ""}
              {" · "}{s.active.local ? t("on this computer or your network") : t("a hosted service")}
            </p>
          )}
          {error && <p className="disclaimer">{error}</p>}
          {saved && !dirty && <p className="checks-ok small">{t("Saved.")}</p>}
          {test && (
            test.ok
              ? <p className="checks-ok small">
                  {t("The server answers.")}{" "}
                  {test.models.length > 0 && t("It lists {n} model(s).", { n: test.models.length })}{" "}
                  {test.has_model === false && t("The model name is not among them.")}
                  {test.has_model === null && test.models.length > 1 && !test.model && t("Pick one under Model name if the server needs it.")}
                </p>
              : <p className="disclaimer">{t("The test failed: {why}", { why: test.error ?? "" })}</p>
          )}

          <div className="ms-actions">
            <button type="button" className="quiet" disabled={busy || !s?.editable}
              onClick={() => run(llmSettings.reset)}>{t("Reset to default")}</button>
            <button type="button" disabled={busy || !!dirty} title={dirty ? t("Save first") : undefined} onClick={check}>
              {t("Test connection")}
            </button>
            <button type="submit" className="primary" disabled={busy || !s?.editable || !dirty}>{t("Save")}</button>
            <button type="button" onClick={() => ref.current?.close()}>{t("Close")}</button>
          </div>
        </form>
      </dialog>
    </>
  );
}
