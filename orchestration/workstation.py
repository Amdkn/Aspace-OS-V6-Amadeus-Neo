"""Brief STAP « agent-office » (ADR 0031, chaîne 7, P12 et P20).

Concept relevé dans agent-office (MIT, révision 67ceb6d) et réécrit, rien n'est copié :
chaque agent a un poste à lui, un worktree Git tiré de la dernière version d'origine,
sur sa propre branche, avec un dossier de mémoire. Le poste survit à la session.
Un agent ne touche jamais le poste d'un autre.

Bibliothèque standard seulement. Le registre des postes est un fichier JSON en clair (ADR 0029).
"""
import json
import os
import re
import subprocess

AGENT_ID = re.compile(r"^[a-z][a-z0-9-]{1,31}$")


class StationError(Exception):
    pass


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class Workstations:
    def __init__(self, repo, home, base="main"):
        self.repo = os.path.abspath(repo)
        self.home = os.path.abspath(home)
        self.base = base
        self.index = os.path.join(self.home, "stations.json")
        os.makedirs(self.home, exist_ok=True)
        self._stations = self._load()

    def _load(self):
        if not os.path.exists(self.index):
            return {}
        with open(self.index, encoding="utf-8") as f:
            return json.load(f)

    def _save(self):
        tmp = self.index + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._stations, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, self.index)

    def get(self, agent):
        return self._stations.get(agent)

    def create(self, agent, provider):
        if not AGENT_ID.match(agent or ""):
            raise StationError(f"identifiant d'agent invalide : {agent!r}")
        if not provider:
            raise StationError("le fournisseur de l'agent est requis")
        if agent in self._stations:
            return self._stations[agent]
        _git(self.repo, "fetch", "-q", "origin", self.base)
        base_sha = _git(self.repo, "rev-parse", f"origin/{self.base}")
        path = os.path.join(self.home, agent, "worktree")
        memory = os.path.join(self.home, agent, "memoire")
        branch = f"agent/{agent}"
        os.makedirs(memory, exist_ok=True)
        _git(self.repo, "worktree", "add", "-q", "-b", branch, path, base_sha)
        self._stations[agent] = {"agent": agent, "provider": provider, "branch": branch,
                                 "worktree": path, "memory": memory, "base": base_sha}
        self._save()
        return self._stations[agent]

    def owner_of(self, path):
        p = os.path.realpath(path)
        for s in self._stations.values():
            root = os.path.realpath(os.path.join(self.home, s["agent"]))
            if p == root or p.startswith(root + os.sep):
                return s["agent"]
        return None

    def check_access(self, agent, path):
        """Lève StationError si l'agent veut écrire hors de son propre poste."""
        if agent not in self._stations:
            raise StationError(f"agent sans poste : {agent}")
        owner = self.owner_of(path)
        if owner != agent:
            raise StationError(f"{agent} ne peut pas écrire dans le poste de {owner or 'personne'}")
        return True
