import socket, threading, psutil, time, json, requests, base64, os, winsound, tempfile, shutil
import tkinter as tk
from tkinter import scrolledtext, simpledialog, messagebox, filedialog, ttk
import sounddevice as sd
import numpy as np
from PIL import Image, ImageTk

# --- CONFIG ---
ENCODED_TOKEN = "PASTE_YOUR_TOKEN_HERE"
ENCODED_ID = "PASTE_YOUR_GIST_ID_HERE"
GITHUB_TOKEN = base64.b64decode(ENCODED_TOKEN).decode() if "PASTE" not in ENCODED_TOKEN else ""
GIST_ID = base64.b64decode(ENCODED_ID).decode() if "PASTE" not in ENCODED_ID else ""
DEFAULT_HANDSHAKE = "3sE#Q9R5Huu3*QCu8T46yGHVX0^b0py25cA*9HwBKex^M@0hhEjGFu&wc4JjqC5e"

class ChameleonChat:
    def __init__(self, root):
        self.root = root
        self.root.title("Chameleon Chat")
        self.username = "User"
        self.client_socket = None
        self.server_socket = None
        self.hosting_active = False
        self.server_active_users = {} # {Name: Socket}
        self.ban_list = set()
        
        # Voice & UI State
        self.voice_connected = False
        self.mic_muted = False
        self.active_speakers = {} # {Name: Timestamp}
        self.image_refs = []
        self.current_port = 5555
        
        # Performance
        self.ping_ms = 0
        self.temp_dir = os.path.join(tempfile.gettempdir(), "ChameleonCache")
        if not os.path.exists(self.temp_dir): os.makedirs(self.temp_dir)

        self.setup_ui()
        self.unlock_profile()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.cleanup_loop()

    def setup_ui(self):
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(padx=10, pady=5, fill=tk.BOTH, expand=True)

        # Sidebar
        self.sidebar = tk.Frame(self.main_frame)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        tk.Label(self.sidebar, text="Lobby", font=('Arial', 10, 'bold')).pack()
        self.room_list = tk.Listbox(self.sidebar, width=22)
        self.room_list.pack(fill=tk.Y, expand=True)
        tk.Button(self.sidebar, text="Refresh", command=self.refresh_lobby).pack(fill=tk.X)
        tk.Button(self.sidebar, text="Join", command=self.join_room).pack(fill=tk.X)
        tk.Button(self.sidebar, text="HOST", bg="#2ecc71", command=self.host_room).pack(fill=tk.X)

        # Chat
        self.chat_frame = tk.Frame(self.main_frame)
        self.chat_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        self.chat_log = scrolledtext.ScrolledText(self.chat_frame, state='disabled', wrap=tk.WORD)
        self.chat_log.pack(fill=tk.BOTH, expand=True)

        # Tools
        self.tools = tk.Frame(self.chat_frame)
        self.tools.pack(fill=tk.X, pady=2)
        tk.Button(self.tools, text="📎", command=self.send_file_prompt).pack(side=tk.LEFT)
        self.vc_btn = tk.Button(self.tools, text="Join VC", command=self.toggle_vc)
        self.vc_btn.pack(side=tk.LEFT, padx=5)
        self.mute_btn = tk.Button(self.tools, text="Mute", command=self.toggle_mute, state='disabled')
        self.mute_btn.pack(side=tk.LEFT)
        self.vc_label = tk.Label(self.tools, text="VC: Off", fg="gray")
        self.vc_label.pack(side=tk.LEFT, padx=10)

        self.entry = tk.Entry(self.chat_frame)
        self.entry.pack(fill=tk.X, pady=5)
        self.entry.bind("<Return>", lambda e: self.send_msg())

    # --- ADMIN SYSTEM ---
    def show_admin(self):
        if not self.hosting_active: return
        self.admin_win = tk.Toplevel(self.root)
        self.admin_win.title("Admin Console")
        self.admin_list = tk.Listbox(self.admin_win)
        self.admin_list.pack(fill=tk.BOTH, expand=True, p_x=10, p_y=10)
        for name in self.server_active_users: self.admin_list.insert(tk.END, name)
        tk.Button(self.admin_win, text="Kick", command=self.kick_action).pack()

    def kick_action(self):
        name = self.admin_list.get(tk.ACTIVE)
        if name in self.server_active_users:
            sock = self.server_active_users.pop(name)
            sock.close()
            self.log(f"Admin: Kicked {name}")

    # --- VOICE LOGIC ---
    def toggle_vc(self):
        self.voice_connected = not self.voice_connected
        if self.voice_connected:
            self.vc_btn.config(text="Leave VC", bg="#ff7675")
            self.mute_btn.config(state='normal')
            threading.Thread(target=self.voice_thread, daemon=True).start()
        else:
            self.vc_btn.config(text="Join VC", bg="SystemButtonFace")
            self.mute_btn.config(state='disabled')
            self.vc_label.config(text="VC: Off")

    def toggle_mute(self):
        self.mic_muted = not self.mic_muted
        self.mute_btn.config(bg="#f1c40f" if self.mic_muted else "SystemButtonFace")

    def voice_thread(self):
        with sd.InputStream(samplerate=44100, channels=1, dtype='int16') as stream:
            while self.voice_connected:
                if not self.mic_muted and self.client_socket:
                    data, _ = stream.read(512)
                    try:
                        header = f"VOICE|{self.username}|".encode()
                        self.client_socket.sendall(header + data.tobytes())
                    except: break
                else: time.sleep(0.1)

    # --- NETWORKING ---
    def host_room(self):
        room = simpledialog.askstring("Host", "Room Name:")
        if not room: return
        self.upnp_op(True)
        self.update_gist(room, "online")
        self.hosting_active = True
        threading.Thread(target=self.run_server, daemon=True).start()
        self.connect_to("127.0.0.1", DEFAULT_HANDSHAKE)
        self.show_admin()

    def run_server(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.bind(('0.0.0.0', self.current_port))
        self.server_socket.listen(5)
        while self.hosting_active:
            try:
                c, addr = self.server_socket.accept()
                if addr[0] in self.ban_list: c.close(); continue
                threading.Thread(target=self.relay, args=(c,), daemon=True).start()
            except: break

    def relay(self, c):
        try:
            if c.recv(1024).decode().strip() != DEFAULT_HANDSHAKE: return c.close()
            name = c.recv(1024).decode().strip()
            self.server_active_users[name] = c
            while True:
                data = c.recv(8192)
                if not data: break
                for sock in list(self.server_active_users.values()):
                    if sock != c: sock.sendall(data)
        except: pass

    def recv_loop(self):
        while True:
            try:
                data = self.client_socket.recv(8192)
                if not data: break
                if data.startswith(b"VOICE|"):
                    parts = data.split(b"|", 2)
                    sender = parts[1].decode()
                    self.active_speakers[sender] = time.time()
                    sd.play(np.frombuffer(parts[2], dtype='int16'), 44100)
                elif data.startswith(b"FILE|"): self.handle_file(data.decode())
                else:
                    self.log(data.decode())
                    winsound.Beep(1000, 50)
            except: break

    # --- HELPERS ---
    def log(self, m):
        self.chat_log.config(state='normal')
        self.chat_log.insert(tk.END, m + "\n")
        self.chat_log.config(state='disabled'); self.chat_log.see(tk.END)

    def send_msg(self):
        m = self.entry.get().strip()
        if not m: return
        if m == "/admin": self.show_admin()
        elif m.startswith("/broadcast "):
            m = "📢 ADMIN: " + m.replace("/broadcast ", "").upper()
        if self.client_socket:
            self.client_socket.sendall(f"{self.username}: {m}".encode())
            if not m.startswith("📢"): self.log(f"[You]: {m}")
            self.entry.delete(0, tk.END)

    def upnp_op(self, opening=True):
        try:
            import miniupnpc
            u = miniupnpc.UPnP(); u.discoverdelay = 200; u.discover(); u.selectigd()
            if opening: u.addportmapping(self.current_port, 'TCP', u.lanaddr, self.current_port, 'Chameleon', '')
            else: u.deleteportmapping(self.current_port, 'TCP')
        except: pass

    def update_gist(self, name, status):
        try:
            ip = requests.get('https://api.ipify.org').text if status == "online" else "0.0.0.0"
            payload = {"files": {"rooms.json": {"content": json.dumps([{"name": name, "ip": ip}])}}}
            requests.patch(f"https://api.github.com/gists/{GIST_ID}", json=payload, headers={"Authorization": f"token {GITHUB_TOKEN}"})
        except: pass

    def cleanup_loop(self):
        now = time.time()
        self.active_speakers = {n: t for n, t in self.active_speakers.items() if now - t < 3}
        if self.voice_connected:
            v_text = "In VC: " + (", ".join(self.active_speakers.keys()) if self.active_speakers else "Just You")
            self.vc_label.config(text=v_text)
        self.root.after(2000, self.cleanup_loop)

    def on_closing(self):
        self.upnp_op(False)
        if self.hosting_active: self.update_gist("None", "offline")
        self.root.destroy()

    def unlock_profile(self):
        if os.path.exists("user.json"): self.username = json.load(open("user.json")).get("name", "User")
        else:
            n = simpledialog.askstring("User", "Name:")
            if n: self.username = n; json.dump({"name": n}, open("user.json", "w"))

    def refresh_lobby(self):
        try:
            res = requests.get(f"https://api.github.com/gists/{GIST_ID}")
            rooms = json.loads(res.json()['files']['rooms.json']['content'])
            self.room_list.delete(0, tk.END)
            for r in rooms: 
                if r['ip'] != "0.0.0.0": self.room_list.insert(tk.END, f"🟢 {r['name']} ({r['ip']})")
        except: pass

    def connect_to(self, ip, pw):
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect((ip, self.current_port))
            self.client_socket.sendall(pw.encode().ljust(1024))
            self.client_socket.sendall(self.username.encode().ljust(1024))
            threading.Thread(target=self.recv_loop, daemon=True).start()
        except: self.log("Connection Failed.")

    def join_room(self):
        sel = self.room_list.curselection()
        if sel:
            ip = self.room_list.get(sel[0]).split("(")[1].replace(")", "")
            self.connect_to(ip, DEFAULT_HANDSHAKE)

    def send_file_prompt(self):
        p = filedialog.askopenfilename()
        if p and self.client_socket:
            h = f"FILE|{os.path.basename(p)}|{os.path.getsize(p)}|{self.username}"
            self.client_socket.sendall(h.encode().ljust(1024))
            with open(p, "rb") as f: self.client_socket.sendall(f.read())
            self.log(f"Sent file: {os.path.basename(p)}")

if __name__ == "__main__":
    root = tk.Tk(); root.geometry("750x550")
    app = ChameleonChat(root); root.mainloop()
