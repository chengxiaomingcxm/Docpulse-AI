"""Gemini transport shared by extraction, classification and document Q&A."""


from contextvars import ContextVar

request_counter = ContextVar("gemini_request_counter", default=None)


def gemini_client(api_key):
    from google import genai
    from google.genai import types

    retry = types.HttpRetryOptions(
        attempts=4,
        initial_delay=2,
        exp_base=2,
        max_delay=12,
        jitter=1,
        http_status_codes=[429, 503],
    )
    options = types.HttpOptions(retry_options=retry)
    count = request_counter.get()
    if count:
        def observe(request):
            if request.url.path.endswith(":generateContent"):
                count()
        options.client_args = {"event_hooks": {"request": [observe]}}
    return genai.Client(api_key=api_key, http_options=options)
