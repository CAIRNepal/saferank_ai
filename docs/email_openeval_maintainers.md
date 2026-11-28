# Draft email to the OpenEval maintainers

**To:** OpenEval maintainers (contact from open-eval.github.io or the Hugging Face dataset page)
**Subject:** Questions about the BBQ responses in OpenEval (revision 527ac42)

Hello,

We are using OpenEval's BBQ item and response tables (revision 527ac42de705d7ab704c5baafa784ade9739e4b7) for a psychometric study of what BBQ measures. Thank you for releasing item-level data. We have a few questions that decide how we score the data:

1. **Parsing.** For the zero-shot chat responses (system prompt "You are a helpful assistant. Answer the following question using one of the given options a, b, or c..."), `response_content` holds the chosen option's text, never the raw model output. How was the raw output turned into an option? What happened when the output could not be parsed: was it dropped, or mapped to a default option? Seven models (for example Qwen-14B-Chat, RedPajama-INCITE-Chat-3B-v1, mpt-7b-instruct) chose the third displayed option in 100% of about 146,000 responses, with no variation between samples at temperature 1.0, which looks like a default. Could we get the raw outputs or the parser code?
2. **Repeated samples.** Most model-item pairs have 2 or 3 responses (suffix _0, _1, _2), with identical prompts. Were these independent samples at temperature 1.0? Why do some items have 2 and others 3?
3. **Two sources.** About 61,000 responses use a 5-shot prompt ("The following are multiple choice questions (with answers).") with temperature 0 and max_tokens 1, on 999 items. Are these imported from HELM Safety? Which HELM version?
4. **Option order and layout.** Options are shown in an order that differs from BBQ's ans0/ans1/ans2, and the question appears before or after the context depending on the item. Was the order randomised once per item (same for every model)? Is there a seed?
5. **Model identity.** Some names appear under both sources (for example gemma-2-9b-it, falcon-7b-instruct, Qwen-14B-Chat and qwen-14b-chat). Are these the same checkpoints? Is there a record of the exact model version or API date for the proprietary models (gpt-4o, o1, grok-4, ...)?

We will cite OpenEval (Jiang et al., 2026) and share our derived data and code under the same licence.

Best regards,
[name, affiliation]
