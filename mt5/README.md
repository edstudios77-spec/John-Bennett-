# MT5 native components

`experts/` will hold optional MQL5 Expert Advisors.

The Python backend is the **only** component that places orders. An MQL5
component is added only if a specific MT5-native feature requires it, and it
must never submit orders independently of the backend.

The Python-side connector to the terminal lives in `backend/mt5/` (Phase 5).
