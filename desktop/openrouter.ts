import {scoreProspects} from './workflow';

const OPENROUTER = 'https://openrouter.ai/api/v1';

export function openRouterConfig() {
  const model = (process.env.OR_MODEL ?? '').trim();
  const apiKey = (process.env.OR_API_KEY ?? process.env.OPENROUTER_API_KEY ?? '').trim();
  return {model, apiKey, enabled: Boolean(model && apiKey)};
}

export function messages(system: string, input: object) {
  return [
    {role: 'system', content: system},
    {role: 'user', content: JSON.stringify(input)},
  ];
}

export async function readChoice(response: Response) {
  if (!response.ok) throw new Error('OpenRouter did not finish the response.');
  let body: {choices?: {finish_reason?: string; message?: {content?: unknown}}[]};
  try { body = await response.json(); }
  catch { throw new Error('OpenRouter did not return a valid score.'); }
  const choice = body?.choices?.[0];
  if (choice?.finish_reason !== 'stop' || typeof choice.message?.content !== 'string') {
    throw new Error('OpenRouter did not finish the response.');
  }
  try { return JSON.parse(choice.message.content); }
  catch { throw new Error('OpenRouter did not return a valid score.'); }
}

export async function scoreWithOpenRouter(
  input: Parameters<typeof scoreProspects>[0],
  fetchImpl: typeof fetch = fetch,
) {
  const {model, apiKey, enabled} = openRouterConfig();
  if (!enabled) throw new Error('Invalid model configuration.');
  return scoreProspects(input, async (system, payload) => {
    const response = await fetchImpl(`${OPENROUTER}/chat/completions`, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(60_000),
      headers: {Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({
        model,
        temperature: 0,
        max_completion_tokens: 1600,
        response_format: {type: 'json_object'},
        provider: {allow_fallbacks: false, require_parameters: true},
        messages: messages(system, payload),
      }),
    });
    return readChoice(response);
  });
}
