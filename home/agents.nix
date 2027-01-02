{ llm-agents, ... }:

{
  home.packages = with llm-agents; [
    freebuff
    kilocode-cli
    omp
    opencode
  ];
}
