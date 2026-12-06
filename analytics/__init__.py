"""
Hexis Analytics — bancada de indexação e análise das aquisições do Hexis
Forensics.

Programa separado da suíte de aquisição. **Lê** as aquisições seladas sem
tocá-las — nunca escreve dentro de uma pasta de aquisição — e apresenta o
conteúdo de forma navegável (Indexador) e, mais adiante, os vínculos entre
fontes (Analisador).

Mesma arquitetura em camadas da suíte:

    analytics/ui/  ──▶  analytics/services/  ──▶  analytics/core/

`analytics/core/` é regra pura e **nunca importa PySide6**. Reutiliza o
`core` da suíte (nomenclatura de caso em `core.case`, manifesto em
`core.hashing`): a estrutura de pastas e o selo são os mesmos, e duplicar
essas regras já causou defeito neste projeto.
"""
