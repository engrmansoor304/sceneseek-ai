"""Windows launcher window. Never print codes, tokens or raw child output."""
import os
from queue import SimpleQueue
from threading import Thread
from time import monotonic
import tkinter as tk

from .studio_launcher import Studio


class Window:
    def __init__(self, root, session):
        self.root, self.session = root, session
        self.events = SimpleQueue()
        self.deadline = None
        self.done = self.stopping = False
        root.title("SceneSeek AI  |  Local launcher")
        root.configure(bg="#121820", padx=26, pady=22)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.stop)
        root.bind("<Escape>", lambda event: self.stop())

        def label(text, size=11, color="#dbe5ed", bold=False):
            widget = tk.Label(root, text=text, bg="#121820", fg=color, wraplength=420,
                              justify="left", anchor="w", font=("Segoe UI", size, "bold" if bold else "normal"))
            widget.pack(fill="x", pady=4)
            return widget

        label("SCENESEEK   /   LOCAL WORKSPACE", 10, "#5ce1c5", True)
        label("Vision Studio", 22, bold=True)
        self.status = label("Starting…")
        self.address = label("", 10, "#a0abba")
        self.code = label("", 26, "#5ce1c5", True)
        self.note = label("Local development   ·   No live GPU worker", 10, "#a0abba")
        strip = tk.Frame(root, bg="#121820", width=430, height=46)
        strip.pack(fill="x", pady=(15, 0))
        strip.pack_propagate(False)
        self.renew = tk.Button(strip, text="New code", state="disabled", command=self.session.renew.set,
                               bg="#5ce1c5", fg="#09181b", relief="flat", width=18)
        self.renew.pack(side="left", fill="y")
        self.quit = tk.Button(strip, text="Stop and close", command=self.stop, bg="#303844",
                              fg="white", relief="flat", width=20)
        self.quit.pack(side="right", fill="y")

    def stop(self):
        if self.done:
            self.root.destroy()
        else:
            self.stopping = True
            self.session.stop.set()
            self.quit.configure(state="disabled")
            self.renew.configure(state="disabled")
            self.code.configure(text="")
            self.status.configure(text="Closing launcher services…")

    def poll(self):
        while not self.events.empty():
            event, message = self.events.get()
            if event == "done":
                self.done = True
                if not message:
                    self.root.destroy()
                    return
                self.status.configure(text=message, fg="#f0c284")
                self.code.configure(text="")
                self.note.configure(text="See docs/launcher.md for troubleshooting.")
                self.address.configure(text="")
                self.renew.configure(state="disabled")
                self.quit.configure(text="Close", state="normal")
                return
            if self.stopping:
                continue
            if event == "code":
                self.deadline = monotonic() + 120
                self.status.configure(text="Select Connect API in Studio and type this code.")
                self.address.configure(text=self.session.config.url + "    ·    Local API ready")
                self.code.configure(text=message)
                self.renew.configure(state="normal")
            elif event == "paired":
                self.deadline = None
                self.code.configure(text="")
                self.status.configure(text=message)
                self.note.configure(text="Local mode   ·   Keep this window open while using Studio.")
            else:
                self.status.configure(text=message)
        if self.deadline and not self.stopping:
            seconds = int(self.deadline - monotonic() + .99)
            if seconds <= 0:
                self.code.configure(text="")
                self.note.configure(text="Code expired. Select New code to pair.")
                self.deadline = None
            else:
                self.note.configure(text=f"Single use   ·   {seconds}s remaining   ·   Keep this window open")
        self.root.after(150, self.poll)


def main():
    root = tk.Tk()
    session = Studio()
    window = Window(root, session)
    thread = Thread(target=session.run, args=(window.events, os.startfile))
    thread.start()
    try:
        window.poll()
        root.mainloop()
    finally:
        session.stop.set()
        thread.join()


if __name__ == "__main__":
    main()
