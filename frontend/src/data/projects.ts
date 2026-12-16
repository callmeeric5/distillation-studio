import transcendenceCover from '../assets/transcendence-cover.png';
import mazeCover from '../assets/a-maze-ing-cover.png';
import agentSmithCover from '../assets/agent-smith-cover.png';
import callMeMaybeCover from '../assets/call-me-maybe-cover.png';
import codexionCover from '../assets/codexion-cover.png';
import flyInCover from '../assets/fly-in-cover.png';
import pacManCover from '../assets/pac-man-cover.png';
import pushSwapCover from '../assets/push-swap-cover.png';
import ragCover from '../assets/rag-cover.png';
import orderRecoveryCover from '../assets/order-recovery-agent-cover.png';
import traceOpsCover from '../assets/trace-ops-agent-cover.png';
import tapCover from '../assets/tap-cover.png';
import type { Project, ProjectStatus, StatusFilter, TabKey } from '../types/projects';

export const tabs: Array<{ key: TabKey; label: string }> = [
  { key: 'projects42', label: 'Projects in 42' },
  { key: 'fun', label: 'Fun projects' },
  { key: 'about', label: 'About me' },
];

export const projects42: Project[] = [
  {
    title: 'Transcendence',
    category: '42 project',
    language: 'Python / FastAPI / PostgreSQL',
    status: 'ready',
    description:
      'Scan a simulated inbox, map your digital footprint and draft a GDPR erasure request with Qwen.',
    fullDescription:
      'Explore a team project from 42 Paris. Start with one of three fictional inboxes. The Python scanner groups email headers by domain and estimates risk from account activity, data types and deletion difficulty. Explore the results in Orbit, then use Qwen to draft a French erasure letter and track a simulated response. No email account is connected and no messages are sent.',
    coverImage: transcendenceCover,
    slug: 'transcendence',
    routeSlug: 'transcendence',
    tags: ['Digital privacy', 'GDPR', 'Qwen'],
  },
  {
    title: 'The_Answer_Protocol',
    category: '42 project',
    language: 'Rust / TCP / WebSocket',
    status: 'ready',
    description:
      'A shared-world text adventure where players explore, chat, form groups, move unique items, fight, and complete quests in real time.',
    fullDescription:
      'The Answer Protocol is a Rust multiplayer adventure built around a line-based TCP protocol. The authoritative server owns one shared nine-room world while this browser studio bridges its live protocol through FastAPI, turning rooms, combat, quests, groups, chat, and asynchronous events into a visual interface without moving the game rules into React.',
    coverImage: tapCover,
    slug: 'tap',
    routeSlug: 'tap',
    tags: ['Rust', 'TCP protocol', 'multiplayer'],
  },
  {
    title: 'Agent_Smith',
    category: '42 project',
    language: 'AI / Python / MCP / Docker',
    status: 'ready',
    description:
      'A sandboxed code agent that solves function challenges and real repository bugs through a visible Thought, Code, Observation loop.',
    fullDescription:
      'Agent_Smith is a compact code-agent framework for MBPP and SWE-bench. Choose a verified provider and model, supply a request-only API key, then watch the agent inspect, execute, test, and repair code inside isolated Docker sandboxes before returning verified Python source or a Git patch.',
    endpoint: '/api/projects/agent-smith/runs',
    coverImage: agentSmithCover,
    slug: 'agent-smith',
    routeSlug: 'agent_smith',
    tags: ['Code Agent', 'MCP', 'SWE-bench'],
  },
  {
    title: 'A_Maze_Ing',
    category: '42 project',
    language: 'Common Core / python',
    status: 'ready',
    description: 'An interactive maze project for generating, solving, and replaying maze algorithms in the browser.',
    fullDescription:
      'A_Maze_Ing turns maze generation and solving into an interactive study surface. Configure the dimensions, entry, exit, 42 pattern, generation strategy, solver, seed, and visual theme, then watch the maze carve and solve itself step by step.',
    endpoint: '/api/projects/a-maze-ing/run',
    coverImage: mazeCover,
    slug: 'a-maze-ing',
    routeSlug: 'a_maze_ing',
    tags: ['maze', 'algorithm', 'runner'],
  },
  {
    title: 'Pac_Man',
    category: '42 project',
    language: 'Common Core / python',
    status: 'ready',
    description: 'A multi-level browser arcade game with maze movement, ghost AI, scoring, and a live leaderboard.',
    fullDescription:
      'Pac_Man adapts the original Python Arcade project into a browser-playable Canvas game. Move through generated mazes, collect pacgums, use power dots to turn the chase around, advance through several levels, then let the Postgres-backed leaderboard save eligible runs automatically.',
    coverImage: pacManCover,
    slug: 'pacman',
    routeSlug: 'pac-man',
    tags: ['game', 'maze', 'ghost AI'],
  },
  {
    title: 'Fly_In',
    category: '42 project',
    language: 'Common Core / python',
    status: 'ready',
    description: 'A turn-by-turn drone routing simulation with capacity-aware zones, connections, and route playback.',
    fullDescription:
      'Fly_In routes drones from a start zone to an end zone through a constrained network. The shared FastAPI backend reads the original map files, computes drone paths, runs the turn scheduler, and returns a trace that the browser replays as moving and waiting drones.',
    endpoint: '/api/projects/fly-in/maps',
    coverImage: flyInCover,
    slug: 'flyin',
    routeSlug: 'fly-in',
    tags: ['routing', 'simulation', 'capacity'],
  },
  {
    title: 'Call_Me_Maybe',
    category: '42 project',
    language: 'Common Core / python',
    status: 'ready',
    description: 'A constrained function-calling demo that turns natural-language prompts into typed function calls.',
    fullDescription:
      'Call_Me_Maybe uses a small Qwen model to choose one valid function name through prefix-constrained decoding, then extracts parameters in Python from the selected function prototype. Edit the prompt and function definition JSON to inspect how the backend produces a structured function call without asking the model to write JSON directly.',
    endpoint: '/api/projects/call-me-maybe/run',
    coverImage: callMeMaybeCover,
    slug: 'call-me-maybe',
    routeSlug: 'call_me_maybe',
    tags: ['function calling', 'Qwen', 'constrained decoding'],
  },
  {
    title: 'RAG',
    category: '42 project',
    language: 'Common Core / python / LLM',
    status: 'ready',
    description:
      'A grounded question-answering system that retrieves exact vLLM source passages with BM25 before generating an answer.',
    fullDescription:
      'RAG searches a bundled vLLM 0.10.1 source tree with a character-accurate BM25 index, retrieves the strongest code and documentation passages, and asks a small Qwen model to answer using only that context. Explore the returned file ranges and source snippets alongside every answer.',
    endpoint: '/api/projects/rag/answer',
    coverImage: ragCover,
    slug: 'rag',
    routeSlug: 'rag',
    tags: ['BM25', 'retrieval', 'Qwen'],
  },
  {
    title: 'Push_Swap',
    category: '42 project',
    language: 'Common Core / c',
    status: 'ready',
    description: 'A sorting algorithm project built around constrained stack operations and move-count optimization.',
    fullDescription:
      'Push_Swap explores how to sort integer inputs using only a constrained set of stack operations. The interactive page generates inputs, sends them to the shared FastAPI backend, runs the C binary, then replays the returned operations so move count, stack state, and algorithm behavior can be inspected step by step.',
    endpoint: '/api/projects/push-swap/run',
    coverImage: pushSwapCover,
    slug: 'push-swap',
    routeSlug: 'push_swap',
    tags: ['sorting', 'stacks', 'optimization'],
  },
  {
    title: 'Codexion',
    category: '42 project',
    language: 'Common Core / c',
    status: 'ready',
    description: 'A pthread scheduling simulation where coders compete for paired USB dongles under burnout deadlines.',
    fullDescription:
      'Codexion runs the original C concurrency simulation through the shared FastAPI backend. Configure coder count, burnout timing, compile/debug/refactor durations, required compile cycles, dongle cooldown, and FIFO or EDF scheduling, then replay the returned trace to inspect coder states and dongle ownership.',
    endpoint: '/api/projects/codexion/run',
    coverImage: codexionCover,
    slug: 'codexion',
    routeSlug: 'codexion',
    tags: ['pthreads', 'scheduler', 'simulation'],
  },
];

export const funProjects: Project[] = [
  {
    title: 'Order_Recovery_Agent',
    category: 'Fun project',
    language: 'LLM / Python / FastAPI',
    status: 'ready',
    description:
      'See how a delivery agent honors checkout preferences, handles delays and verifies a booking after a timeout.',
    fullDescription:
      'Try a customer request, from tracking a parcel to changing a delivery. The agent checks permissions, deadlines and merchant costs before booking. Compare automatic recovery with operator review, or change carrier availability to see how the agent replans without booking twice.',
    endpoint: '/api/projects/order-recovery-agent/cases',
    coverImage: orderRecoveryCover,
    slug: 'order-recovery-agent',
    routeSlug: 'order_recovery_agent',
    tags: ['AI Agent', 'Human-in-the-loop', 'Transaction Recovery'],
  },
  {
    title: 'Trace_Ops_Agent',
    category: 'Fun project',
    language: 'LLM / FastAPI / ops',
    status: 'ready',
    description:
      'An incident diagnosis assistant that turns logs and alerts into a structured operations report.',
    fullDescription:
      'Trace_Ops_Agent is a lightweight portfolio version of an SRE diagnostic assistant. Enter an incident, paste logs, choose a provider and model, and the shared FastAPI backend calls your selected LLM with your request-only API key to produce a root cause, evidence chain, recommended actions, and confidence.',
    endpoint: '/api/projects/trace-ops-agent/diagnose',
    coverImage: traceOpsCover,
    slug: 'trace-ops-agent',
    routeSlug: 'trace_ops_agent',
    tags: ['ReAct Agent', 'LangGraph', 'LangChain'],
  },
];
export const statusOrder: ProjectStatus[] = ['ready', 'coming soon', 'in progress'];
export const statusFilters: StatusFilter[] = ['all', ...statusOrder];
export const allProjects = [...projects42, ...funProjects];
