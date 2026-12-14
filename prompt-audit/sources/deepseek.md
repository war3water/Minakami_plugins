# DeepSeek — source detail

Read by `check-sources` when it compares DeepSeek's pages. Each page section states what is distilled now, at which scope, and what is excluded; it is rewritten, never appended to, when the page changes (see "Keeping the registry bounded" in `SOURCES.md`). "All models" means `references/providers/deepseek.md`.

## Known matches at last discovery (2026-12-12)

From the sitemap: `guides/json_mode`, `guides/tool_calls`, `guides/thinking_mode`, `guides/multi_round_chat`, `guides/chat_prefix_completion`, `guides/fim_completion`, `guides/vision`, `guides/latest_reminder`, `guides/document_parsing`, `guides/web_tools`, `guides/anthropic_api`, `guides/responses_api`, `guides/files_api`, `guides/kv_cache`, `guides/search`, `guides/safety`, `guides/asr`, `guides/tts`, `guides/ocr`, `guides/build_a_chatbot`, `guides/conversation_title`, `quick_start/pricing`, `updates`, `news/news261017`, `news/news261113`.

## Seen, not registered

- The other `guides/*` pages (thinking mode, multi-round chat, prefix completion, FIM, vision, file parsing, web tools, the user metadata marker, the Anthropic and Responses API formats, files, KV cache, search, safety, speech, OCR, the chatbot and conversation-title walkthroughs): API parameters, application APIs and message structure only; no prompt text.
- `news/*`: release notes; model changes are read from the model list.
- Hugging Face cards `deepseek-ai/DeepSeek-V4.1-Flash-1017` and `DeepSeek-V4-Pro-0813`: sampling, context window, and chat-template tooling only.
- DeepSeek publishes no prompting guide; the old `/prompt-library/` path returns the site's fallback page.

## JSON Output

- **Distilled (all models):** in JSON output mode, include the word "json" and an example of the desired JSON in the prompt; a blank reply can be fixed by changing the prompt (§JSON output). With Moonshot and Qwen, the basis of `general.md` "JSON output mode states the shape".
- **Excluded:** the `response_format` parameter, `max_tokens` advice, retry handling in code.
- **Outline (H1 › H2):** JSON Output › Notice; Sample Code

## Tool Calls

Replaces `guides/function_calling`, which now returns the site's fallback page.

- **Candidates:** with deferred tool loading (`deepseek-flash`; ignored on `deepseek-v4-pro`), the deferred schemas are invisible, so "the model needs another way to learn what it can load: describe the catalog in the search tool's description, or add a system message that lists the available deferred tools". With Moonshot's tool-calling guide (advertise the searchable domains), two providers state it: a universal candidate for `agentic.md`.
- **Excluded (expected):** the API formats for deferred loading, mid-conversation tool and system messages, `strict` mode and its JSON Schema types.
- **Outline (H1 › H2 › H3):** Tool Calls › Non-thinking Mode (Sample Code) › Thinking Mode › Deferred Tool Loading (Anthropic API; Responses API; Chat Completion API) › Inserting Tool Calls Mid-Conversation (Inserting System Messages Mid-Conversation) › `strict` Mode (Beta) (Support Json Schema Types In `strict` Mode)
