"""Micro-mesures : coût unitaire des widgets CTk vs Tk natifs (création + premier affichage)."""
import statistics
import time
import tkinter as tk

import customtkinter as ctk

pc = time.perf_counter
app = ctk.CTk()
app.geometry("1100x700")
police = ctk.CTkFont(family="Segoe UI", size=13)
app.update()


def cout(fabrique, n=100, rep=5):
    d = []
    for _ in range(rep):
        cadre = tk.Frame(app)
        cadre.pack(fill="both", expand=True)
        a = pc()
        for i in range(n):
            fabrique(cadre).grid(row=i // 4, column=i % 4, sticky="ew")
        app.update()
        d.append((pc() - a) * 1000 / n)
        cadre.destroy()
        app.update()
    return statistics.median(d)


lignes = [
    ("CTkEntry", lambda p: ctk.CTkEntry(p, height=32, corner_radius=6, border_width=1, font=police)),
    ("tk.Entry (bordure plate)", lambda p: tk.Entry(p, relief="solid", bd=1, font=("Segoe UI", 10))),
    ("CTkLabel", lambda p: ctk.CTkLabel(p, text="Talon", font=police)),
    ("tk.Label", lambda p: tk.Label(p, text="Talon", font=("Segoe UI", 10))),
    ("CTkFrame (coins arrondis)", lambda p: ctk.CTkFrame(p, corner_radius=6, border_width=1, height=20)),
    ("CTkFrame transparent", lambda p: ctk.CTkFrame(p, fg_color="transparent", height=20)),
    ("tk.Frame", lambda p: tk.Frame(p, height=20)),
    ("CTkTextbox", lambda p: ctk.CTkTextbox(p, height=100, border_width=1, corner_radius=8, font=police)),
    ("CTkButton", lambda p: ctk.CTkButton(p, text="Ouvrir", font=police)),
]
for nom, f in lignes:
    print(f"{nom:28s} {cout(f):6.2f} ms / widget")
app.destroy()
