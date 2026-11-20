from backend.providers.mock import MockVideoProvider


class MockVideoProviderFactory:
    """
    Test factory that always returns MockVideoProvider.

    This allows the complete generation pipeline
    to be tested without consuming real inference
    credits.
    """

    @staticmethod
    def create(model):
        return MockVideoProvider(model)