from classifier.rule_based import ClassificationResult


class LLMClassifier:
    """Interface placeholder for a future terms-compliant LLM classifier."""

    def classify(self, title: str, description: str) -> ClassificationResult:
        raise NotImplementedError("LLM classification is not implemented in the MVP scaffold.")
