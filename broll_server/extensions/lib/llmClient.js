'use strict';

const XAI_URL = 'https://api.x.ai/v1/chat/completions';
const ANTHROPIC_URL = 'https://api.anthropic.com/v1/messages';
const OPENAI_URL = (process.env.OPENAI_BASE || 'https://api.openai.com/v1').replace(/\/$/, '') + '/chat/completions';

async function chatCompletion({ system, user, temperature = 0.85, maxTokens = 800, jsonMode = false }) {
  const xaiKey = process.env.XAI_API_KEY || process.env.XAI_API_KEY_FALLBACK;
  if (xaiKey) {
    const body = {
      model: process.env.XAI_MODEL || 'grok-2-vision-1212',
      messages: [
        { role: 'system', content: system },
        { role: 'user', content: user },
      ],
      temperature,
      max_tokens: maxTokens,
    };
    const res = await fetch(XAI_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${xaiKey}`,
      },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`xAI error ${res.status}: ${err.slice(0, 200)}`);
    }
    const data = await res.json();
    return {
      text: data.choices?.[0]?.message?.content || '',
      model: body.model,
      provider: 'xai',
    };
  }

  const anthropicKey = process.env.ANTHROPIC_API_KEY;
  if (anthropicKey) {
    const res = await fetch(ANTHROPIC_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': anthropicKey,
        'anthropic-version': '2023-06-01',
      },
      body: JSON.stringify({
        model: process.env.ANTHROPIC_MODEL || 'claude-sonnet-4-20250514',
        max_tokens: maxTokens,
        temperature,
        system,
        messages: [{ role: 'user', content: user }],
      }),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`Anthropic error ${res.status}: ${err.slice(0, 200)}`);
    }
    const data = await res.json();
    const text = (data.content || []).map((b) => b.text || '').join('');
    return { text, model: process.env.ANTHROPIC_MODEL || 'claude-sonnet-4-20250514', provider: 'anthropic' };
  }

  const openaiKey = process.env.OPENAI_API_KEY;
  if (openaiKey) {
    const body = {
      model: process.env.OPENAI_MODEL || 'gpt-4o-mini',
      messages: [
        { role: 'system', content: system },
        { role: 'user', content: user },
      ],
      temperature,
      max_tokens: maxTokens,
    };
    if (jsonMode) body.response_format = { type: 'json_object' };
    const res = await fetch(OPENAI_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${openaiKey}`,
      },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`OpenAI error ${res.status}: ${err.slice(0, 200)}`);
    }
    const data = await res.json();
    return {
      text: data.choices?.[0]?.message?.content || '',
      model: body.model,
      provider: 'openai',
    };
  }

  throw new Error('No LLM API key configured (XAI_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY)');
}

/** Vision call — xAI grok vision or OpenAI gpt-4o with image. */
async function visionCompletion({ system, userText, imageBase64, mimeType = 'image/jpeg', temperature = 0.8 }) {
  const xaiKey = process.env.XAI_API_KEY || process.env.XAI_API_KEY_FALLBACK;
  if (xaiKey) {
    const res = await fetch(XAI_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${xaiKey}`,
      },
      body: JSON.stringify({
        model: process.env.XAI_VISION_MODEL || 'grok-2-vision-1212',
        messages: [
          { role: 'system', content: system },
          {
            role: 'user',
            content: [
              { type: 'text', text: userText },
              {
                type: 'image_url',
                image_url: { url: `data:${mimeType};base64,${imageBase64}`, detail: 'low' },
              },
            ],
          },
        ],
        temperature,
        max_tokens: 900,
      }),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`xAI vision error ${res.status}: ${err.slice(0, 200)}`);
    }
    const data = await res.json();
    return {
      text: data.choices?.[0]?.message?.content || '',
      model: process.env.XAI_VISION_MODEL || 'grok-2-vision-1212',
      provider: 'xai-vision',
    };
  }

  const openaiKey = process.env.OPENAI_API_KEY;
  if (openaiKey) {
    const res = await fetch(OPENAI_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${openaiKey}`,
      },
      body: JSON.stringify({
        model: 'gpt-4o-mini',
        messages: [
          { role: 'system', content: system },
          {
            role: 'user',
            content: [
              { type: 'text', text: userText },
              { type: 'image_url', image_url: { url: `data:${mimeType};base64,${imageBase64}` } },
            ],
          },
        ],
        temperature,
        max_tokens: 900,
      }),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`OpenAI vision error ${res.status}: ${err.slice(0, 200)}`);
    }
    const data = await res.json();
    return { text: data.choices?.[0]?.message?.content || '', model: 'gpt-4o-mini', provider: 'openai-vision' };
  }

  return chatCompletion({ system, user: userText, temperature });
}

module.exports = { chatCompletion, visionCompletion };
