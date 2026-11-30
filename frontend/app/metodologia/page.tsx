import type { Metadata } from "next";
import { ProsePage } from "@/components/Prose";

export const metadata: Metadata = {
  title: "Metodologia",
  description: "Fórmulas, testes estatísticos, simulação e auditoria usados no LOTO INTELLIGENCE LAB.",
  alternates: { canonical: "/metodologia" },
};

export default function Page() {
  return (
    <ProsePage title="Metodologia" intro="Como cada número do laboratório é produzido, e o que ele não significa.">
      <h2>1. Dados oficiais</h2>
      <p>Os resultados são importados da API pública do portal de loterias da CAIXA ou por arquivo CSV enviado por um administrador. Cada concurso é validado: 15 dezenas distintas, todas entre 1 e 25, data não futura. Concursos repetidos são ignorados; divergências entre fontes são registradas como revisões pendentes e nunca sobrescrevem o dado existente sem aprovação.</p>

      <h2>2. Probabilidade exata</h2>
      <p>O universo da Lotofácil tem <code>C(25,15) = 3.268.760</code> combinações. O número de acertos de uma aposta com n dezenas segue a distribuição hipergeométrica:</p>
      <p><code>P(X = k) = C(15,k) · C(10, n − k) / C(25, n)</code></p>
      <p>Os cálculos usam aritmética racional (frações exatas). Para carteiras com várias apostas, o sistema enumera todos os 3.268.760 resultados possíveis e calcula a distribuição exata do melhor acerto e do número de prêmios.</p>

      <h2>3. Estatística descritiva e inferência</h2>
      <ul>
        <li><strong>Frequência por dezena:</strong> teste binomial exato com <code>p = 15/25</code>, intervalo de Wilson e correção de Benjamini–Hochberg para os 25 testes.</li>
        <li><strong>Uniformidade:</strong> qui-quadrado corrigido para sorteio sem reposição. Como as 25 indicadoras de um sorteio somam sempre 15, a estatística clássica segue <code>c · χ²(24)</code> com <code>c = (1 − p)·N/(N − 1) ≈ 0,4167</code>. Dividimos por c. A calibração (≈ 5% de rejeição sob H0) é verificada em teste automatizado.</li>
        <li><strong>Independência entre concursos:</strong> repetições do concurso anterior comparadas à hipergeométrica exata (média esperada: 9).</li>
        <li><strong>Aleatoriedade da ordem:</strong> teste de sequências de Wald–Wolfowitz por dezena.</li>
        <li><strong>Características</strong> (pares/ímpares, primos, soma, sequências, faixas): distribuição observada vs. distribuição teórica obtida por enumeração completa; qui-quadrado com agrupamento de caudas e tamanho de efeito w de Cohen.</li>
        <li><strong>Estabilidade temporal:</strong> contingência entre blocos com valor-p calibrado por simulação Monte Carlo.</li>
        <li><strong>Pares e trincas:</strong> testes binomiais com correção para 300 pares e 2.300 trincas.</li>
      </ul>

      <h2>4. Laboratório de hipóteses</h2>
      <p>A amostra é dividida em treino e teste em ordem cronológica. O teste roda no treino, com correção de Bonferroni pelo tamanho da família de hipóteses declarada. Em seguida, é repetido na amostra posterior e comparado com sorteios uniformes simulados (taxa de falso positivo e valor-p empírico do efeito). Classificações:</p>
      <ul>
        <li><strong>Sem evidência estatística suficiente:</strong> não significativo no treino após correção.</li>
        <li><strong>Evidência exploratória:</strong> significativo no treino, mas não reproduzido no teste.</li>
        <li><strong>Resultado inconclusivo:</strong> amostra insuficiente ou tendência sem significância no teste.</li>
        <li><strong>Resultado confirmado em amostra independente:</strong> significativo no treino e reproduzido no teste, na mesma direção.</li>
      </ul>
      <p>Mesmo um resultado confirmado não implica vantagem financeira.</p>

      <h2>5. Geração de combinações</h2>
      <p>O modo aleatório sorteia uniformemente entre todas as combinações. O modo configurável enumera o subconjunto que satisfaz os filtros e sorteia uniformemente dentro dele. O modo otimizado usa o solver CP-SAT do Google OR-Tools para minimizar a maior sobreposição entre jogos, com equilíbrio opcional do uso das dezenas. Nenhum modo altera a probabilidade de uma aposta simples: ela continua sendo 1 em 3.268.760.</p>

      <h2>6. Monte Carlo e backtesting</h2>
      <p>O simulador gera sorteios uniformes, marca os resultados como simulados e mostra o cálculo exato ao lado quando disponível. O backtesting walk-forward entrega à estratégia apenas os concursos anteriores a cada data, com seed determinística, e compara com carteiras aleatórias de mesmo tamanho. A significância é obtida por um teste de aleatorização condicional: as carteiras geradas são mantidas e milhares de históricos de sorteios uniformes são reamostrados. Testes de postos (Wilcoxon) e o teste t produziam falsos positivos acima de 5%, porque os prêmios de carteiras correlacionadas têm caudas pesadas; a taxa do teste adotado foi medida em 6,5% em 200 execuções simuladas.</p>

      <h2>7. Auditoria</h2>
      <p>Cada estratégia registrada recebe um hash <code>SHA-256</code> do seu conteúdo canônico mais o hash do registro anterior, formando uma cadeia. O banco recusa alterações e exclusões por gatilho. Depois do sorteio de referência, o resultado é gravado em outra cadeia append-only. Qualquer pessoa pode verificar a integridade em <code>/api/audit/verify</code>.</p>

      <h2>8. Inteligência artificial</h2>
      <p>O LOTO AI ANALYST recebe apenas ferramentas do backend. Os números que ele apresenta vêm dessas ferramentas; o modelo é instruído a não estimar probabilidades, não apresentar previsões e indicar limitações. Sem chave configurada, o assistente fica indisponível. Ele nunca é simulado.</p>
    </ProsePage>
  );
}
