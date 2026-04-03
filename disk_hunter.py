import os
import json
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import subprocess
import shutil
import send2trash
import csv

CACHE_FILE = "cache/scan_cache.json"
TOP_N = 20

os.makedirs("cache", exist_ok=True)

# -----------------------------
# Utilities
# -----------------------------

def bytes_to_gb(size):
    return round(size / (1024 ** 3), 3)

# -----------------------------
# Scan
# -----------------------------

def scan_worker(path, callback):
    def scan_dir(p):
        total_size = 0
        children = []

        try:
            for entry in os.scandir(p):
                try:
                    if entry.is_file():
                        size = entry.stat().st_size
                        children.append({
                            "path": entry.path,
                            "size": size,
                            "type": "file",
                            "children": []
                        })
                        total_size += size

                    elif entry.is_dir():
                        folder = scan_dir(entry.path)
                        children.append(folder)
                        total_size += folder["size"]

                except:
                    pass
        except:
            pass

        return {
            "path": p,
            "size": total_size,
            "type": "folder",
            "children": children
        }

    result = scan_dir(path)
    callback(result)

# -----------------------------
# Cache
# -----------------------------

def save_cache(data):
    with open(CACHE_FILE, "w") as f:
        json.dump(data, f)

def load_cache():
    try:
        with open(CACHE_FILE, "r") as f:
            return json.load(f)
    except:
        return None

# -----------------------------
# Flatten
# -----------------------------

def flatten_tree(node, results):
    results.append(node)
    for child in node["children"]:
        flatten_tree(child, results)

# -----------------------------
# Sorting
# -----------------------------

def sort_column(treeview, col, reverse):
    data = [(treeview.set(k, col), k) for k in treeview.get_children('')]

    try:
        data.sort(key=lambda t: float(t[0].split()[0]), reverse=reverse)
    except:
        data.sort(reverse=reverse)

    for index, (val, k) in enumerate(data):
        treeview.move(k, '', index)

    treeview.heading(col, command=lambda: sort_column(treeview, col, not reverse))

# -----------------------------
# Populate Tree
# -----------------------------

def insert_tree(node, parent=""):
    size_gb = bytes_to_gb(node["size"])

    item = tree.insert(parent, "end",
                       text=os.path.basename(node["path"]) or node["path"],
                       values=(f"{size_gb} GB", node["type"], node["path"]))

    for child in node["children"]:
        insert_tree(child, item)

# -----------------------------
# Biggest Offenders
# -----------------------------

def update_biggest(data):
    flat = []
    flatten_tree(data, flat)

    flat.sort(key=lambda x: x["size"], reverse=True)

    offenders.delete(*offenders.get_children())

    for item in flat[:TOP_N]:
        offenders.insert("", "end",
                         text=os.path.basename(item["path"]) or item["path"],
                         values=(f"{bytes_to_gb(item['size'])} GB",
                                 item["type"],
                                 item["path"]))

# -----------------------------
# Filtering
# -----------------------------

def apply_filters():
    keyword = search_var.get().lower()
    ext = ext_var.get().lower()

    for item in tree.get_children():
        filter_tree(item, keyword, ext)

def filter_tree(item, keyword, ext):
    text = tree.item(item, "text").lower()
    path = tree.item(item, "values")[2].lower()

    visible = True

    if keyword and keyword not in text and keyword not in path:
        visible = False

    if ext and not path.endswith(ext):
        visible = False

    for child in tree.get_children(item):
        if filter_tree(child, keyword, ext):
            visible = True

    tree.detach(item) if not visible else tree.reattach(item, '', 'end')
    return visible

# -----------------------------
# Export CSV
# -----------------------------

def export_csv():
    if not current_data:
        return

    file = filedialog.asksaveasfilename(defaultextension=".csv")
    if not file:
        return

    flat = []
    flatten_tree(current_data, flat)

    with open(file, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Path", "Size (GB)", "Type"])

        for item in flat:
            writer.writerow([item["path"], bytes_to_gb(item["size"]), item["type"]])

    status.set("Exported CSV")

# -----------------------------
# Actions
# -----------------------------

def open_file(path):
    os.startfile(path)

def open_folder(path):
    subprocess.Popen(f'explorer "{path}"')

def soft_delete(path):
    send2trash.send2trash(path)

def hard_delete(path):
    if messagebox.askyesno("Delete", "Permanent delete?"):
        if os.path.isfile(path):
            os.remove(path)
        else:
            shutil.rmtree(path)

# -----------------------------
# Context Menu
# -----------------------------

def show_menu(event, widget):
    item = widget.identify_row(event.y)
    if not item:
        return

    widget.selection_set(item)
    path = widget.item(item, "values")[2]

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="Open", command=lambda: open_file(path))
    menu.add_command(label="Open Folder", command=lambda: open_folder(os.path.dirname(path)))
    menu.add_separator()
    menu.add_command(label="Soft Delete", command=lambda: soft_delete(path))
    menu.add_command(label="Hard Delete", command=lambda: hard_delete(path))

    menu.post(event.x_root, event.y_root)

# -----------------------------
# Scan Trigger
# -----------------------------

def start_scan():
    path = path_var.get()
    status.set("Scanning...")

    def done(data):
        global current_data
        current_data = data

        tree.delete(*tree.get_children())
        insert_tree(data)
        update_biggest(data)

        save_cache(data)
        status.set("Done")

    threading.Thread(target=scan_worker,
                     args=(path, lambda d: root.after(0, lambda: done(d))),
                     daemon=True).start()

# -----------------------------
# GUI
# -----------------------------

root = tk.Tk()
root.title("Disk Hunter PRO FINAL")
root.geometry("1300x750")

root.rowconfigure(1, weight=1)
root.columnconfigure(0, weight=1)

# Top bar
top = ttk.Frame(root)
top.grid(row=0, column=0, sticky="ew")

path_var = tk.StringVar()
search_var = tk.StringVar()
ext_var = tk.StringVar()

ttk.Entry(top, textvariable=path_var, width=40).grid(row=0, column=0)
ttk.Button(top, text="Browse", command=lambda: path_var.set(filedialog.askdirectory())).grid(row=0, column=1)
ttk.Button(top, text="Scan", command=start_scan).grid(row=0, column=2)

ttk.Label(top, text="Search").grid(row=0, column=3)
ttk.Entry(top, textvariable=search_var, width=20).grid(row=0, column=4)

ttk.Label(top, text="Ext").grid(row=0, column=5)
ttk.Entry(top, textvariable=ext_var, width=10).grid(row=0, column=6)

ttk.Button(top, text="Apply Filter", command=apply_filters).grid(row=0, column=7)
ttk.Button(top, text="Export CSV", command=export_csv).grid(row=0, column=8)

# Main pane
pane = ttk.PanedWindow(root, orient="horizontal")
pane.grid(row=1, column=0, sticky="nsew")

tree = ttk.Treeview(pane, columns=("Size", "Type", "Path"))
tree.heading("#0", text="Name")
tree.heading("Size", text="Size", command=lambda: sort_column(tree, "Size", False))
tree.heading("Type", text="Type")
tree.bind("<Button-3>", lambda e: show_menu(e, tree))

pane.add(tree, weight=3)

offenders = ttk.Treeview(pane, columns=("Size", "Type", "Path"))
offenders.heading("#0", text="Biggest")
offenders.heading("Size", text="Size", command=lambda: sort_column(offenders, "Size", False))
offenders.heading("Type", text="Type")
offenders.bind("<Button-3>", lambda e: show_menu(e, offenders))

pane.add(offenders, weight=1)

status = tk.StringVar(value="Ready")
ttk.Label(root, textvariable=status).grid(row=2, column=0, sticky="ew")

current_data = load_cache()
if current_data:
    insert_tree(current_data)
    update_biggest(current_data)

root.mainloop()
