# 

I would absolutely retain this idea, but treat it as a separate client of the Sentinel platform—not a component of the monitoring backend.

Its job is to make important information visible without forcing the developer to keep Sentinel's dashboard open.

### **How it should work**

There will be two pieces:

**A. Sentinel web dashboard**

The developer opens Settings and enables Desktop Companion.

**B. Sentinel Desktop Companion**

A separately installed desktop application authenticates with Sentinel and receives notifications from the backend.

The cat should have these states:

|State|Cat behavior|
|---|---|
|Idle|Sitting, blinking, tail movement|
|Working|Typing or inspecting|
|Healthy|Relaxed or happy|
|Warning|Alert expression|
|Critical|Urgent visual indication|
|Success|Celebration animation|
|Offline|Sleeping or disconnected indication|

### **Interaction**

- Appears as a small floating character.
    
- Can be moved by dragging with the mouse.
    
- Stays above other windows where the operating system allows it.
    
- Can be enabled or disabled from the dashboard after installation and pairing.
    
- Clicking it opens the Sentinel dashboard or a detailed incident view.
    
- Notifications appear for important incidents, high cost or pending approvals.
    
- The user can pause notifications or choose which events the cat displays.
    

### **Desktop tech stack**

I would use **PySide6** for the first version. It gives you Python-based desktop UI, system tray support and transparent top-level windows. Its [system tray documentation](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QSystemTrayIcon.html?utm_source=chatgpt.com) describes desktop notifications and tray interaction, while [QWidget documentation](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QWidget.html?utm_source=chatgpt.com) explains transparent windows.

The operating system still matters: window managers handle transparency, always-on-top behavior and dragging differently. In particular, Linux desktop environments and Wayland need dedicated testing.

The architecture should look like this:

```
Sentinel Backend
       |
       | WebSocket / HTTPS
       |
Sentinel Desktop Client
       |
       +---- Floating Cat
       |
       +---- Notification Manager
       |
       +---- Local Animation State Machine
       |
       +---- Open Dashboard Action
```

The cat should not connect directly to production databases or hold provider API keys. It should only receive authorized, limited information from the Sentinel backend.

