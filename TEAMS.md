# Team roster

22 named roles. A definition file is not a running agent; see docs/EVIDENCE.md for actual launches.

| Name | Agent ID | Role | Skills |
|---|---|---|---|
| Aarav Mehta | `aarav-mehta` | Acting Owner, PM and Senior Developer Lead | `sbe-aarav-mehta`, `sbe-delivery` |
| Naina Kapoor | `naina-kapoor` | Independent Second Owner | `sbe-naina-kapoor`, `sbe-alignment` |
| Kavya Rao | `kavya-rao` | Development Lead | `sbe-kavya-rao`, `sbe-fullstack` |
| Meera Shah | `meera-shah` | QA Lead | `sbe-meera-shah`, `sbe-qa` |
| Vikram Sen | `vikram-sen` | Reliability Lead | `sbe-vikram-sen`, `sbe-reliability` |
| Arjun Nair | `arjun-nair` | Senior Application Developer - API and data | `sbe-arjun-nair`, `sbe-data` |
| Isha Kapoor | `isha-kapoor` | Senior Application Developer - Web | `sbe-isha-kapoor`, `sbe-fullstack` |
| Kabir Joshi | `kabir-joshi` | Senior Application Developer - Platform integration | `sbe-kabir-joshi`, `sbe-cursor` |
| Neha Verma | `neha-verma` | Developer 01 - Dashboard and requests | `sbe-neha-verma`, `sbe-fullstack` |
| Rohan Das | `rohan-das` | Developer 02 - Request service | `sbe-rohan-das`, `sbe-data` |
| Ananya Reddy | `ananya-reddy` | Developer 03 - Resource forms | `sbe-ananya-reddy`, `sbe-inventory` |
| Aditya Bose | `aditya-bose` | Developer 04 - Discovery and identity | `sbe-aditya-bose`, `sbe-inventory` |
| Priya Iyer | `priya-iyer` | Developer 05 - MCP and workspace | `sbe-priya-iyer`, `sbe-cursor` |
| Karan Malhotra | `karan-malhotra` | Developer 06 - Validation | `sbe-karan-malhotra`, `sbe-validation` |
| Sana Khan | `sana-khan` | Developer 07 - Onboarding and identity | `sbe-sana-khan`, `sbe-security` |
| Dev Patel | `dev-patel` | Developer 08 - Runs and approvals | `sbe-dev-patel`, `sbe-delivery` |
| Nikhil Banerjee | `nikhil-banerjee` | Senior Reliability Developer 01 - Local platform | `sbe-nikhil-banerjee`, `sbe-reliability` |
| Tanvi Kulkarni | `tanvi-kulkarni` | Senior Reliability Developer 02 - Recovery | `sbe-tanvi-kulkarni`, `sbe-data` |
| Omkar Gupta | `omkar-gupta` | Senior Reliability Developer 03 - Isolation | `sbe-omkar-gupta`, `sbe-validation` |
| Ritu Saxena | `ritu-saxena` | QA 01 - Browser and UX | `sbe-ritu-saxena`, `sbe-qa` |
| Aman Singh | `aman-singh` | QA 02 - API and persistence | `sbe-aman-singh`, `sbe-qa` |
| Zoya Mirza | `zoya-mirza` | QA 03 - Security and workflow | `sbe-zoya-mirza`, `sbe-security` |

## Dispatch and fallback (Laptop 1)
On Laptop 1, the main session is Aarav and dispatches every worker. Batch size follows free memory (usually 1-3).
If a named agent type is not registered in the running session, launch a general agent told to read
`.claude/agents/<id>.md` and its skills. Record it as "fallback", never as the registered role.

## Laptop 2 team (D-028)

Works only on `parallel-development`. The main session there is the Development Team Lead and reports to Aarav. It has no
Owner or PM. The names above are Laptop 1 roles and are not used there.

| Role | Agent ID |
|---|---|
| Senior Developer | `l2-senior-developer` |
| Frontend Developer | `l2-frontend-developer` |
| Backend Developer | `l2-backend-developer` |
| Database Developer | `l2-database-developer` |
| Independent QA Engineer | `l2-qa-engineer` |
| Browser Tester | `l2-browser-tester` |
| Reliability Engineer | `l2-reliability-engineer` |
