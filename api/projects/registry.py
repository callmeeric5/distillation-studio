from __future__ import annotations

from dataclasses import dataclass

from fastapi import APIRouter

from api.projects.a_maze_ing.router import router as a_maze_ing_router
from api.projects.agent_smith.router import router as agent_smith_router
from api.projects.call_me_maybe.router import router as call_me_maybe_router
from api.projects.codexion.router import router as codexion_router
from api.projects.fly_in.router import router as fly_in_router
from api.projects.order_recovery_agent.router import router as order_recovery_agent_router
from api.projects.pacman.router import router as pacman_router
from api.projects.push_swap.router import router as push_swap_router
from api.projects.rag.router import router as rag_router
from api.projects.trace_ops_agent.router import router as trace_ops_agent_router
from api.projects.transcendence.router import router as transcendence_router
from api.projects.tap.router import router as tap_router


@dataclass(frozen=True)
class ProjectRouter:
    prefix: str
    router: APIRouter


PROJECT_ROUTERS = [
    ProjectRouter(prefix="/api/projects/a-maze-ing", router=a_maze_ing_router),
    ProjectRouter(prefix="/api/projects/agent-smith", router=agent_smith_router),
    ProjectRouter(prefix="/api/projects/call-me-maybe", router=call_me_maybe_router),
    ProjectRouter(prefix="/api/projects/codexion", router=codexion_router),
    ProjectRouter(prefix="/api/projects/fly-in", router=fly_in_router),
    ProjectRouter(prefix="/api/projects/order-recovery-agent", router=order_recovery_agent_router),
    ProjectRouter(prefix="/api/projects/pacman", router=pacman_router),
    ProjectRouter(prefix="/api/projects/push-swap", router=push_swap_router),
    ProjectRouter(prefix="/api/projects/rag", router=rag_router),
    ProjectRouter(prefix="/api/projects/trace-ops-agent", router=trace_ops_agent_router),
    ProjectRouter(prefix="/api/projects/transcendence", router=transcendence_router),
    ProjectRouter(prefix="/api/projects/tap", router=tap_router),
]
