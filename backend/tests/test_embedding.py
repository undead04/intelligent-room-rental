import numpy as np
from unittest.mock import MagicMock, patch

from app.services.embedding import EmbeddingModel


def test_embedding_model_format_prefix():
    with patch("app.services.embedding.SentenceTransformer"):
        model = EmbeddingModel(model_name="intfloat/multilingual-e5-base")

        assert model._format_text("tìm phòng trọ quận 10", is_query=True) == "query: tìm phòng trọ quận 10"
        assert model._format_text("query: tìm phòng trọ quận 10", is_query=True) == "query: tìm phòng trọ quận 10"

        assert model._format_text("Vị trí: 150 Bến Vân Đồn", is_query=False) == "passage: Vị trí: 150 Bến Vân Đồn"
        assert model._format_text("passage: Vị trí: 150 Bến Vân Đồn", is_query=False) == "passage: Vị trí: 150 Bến Vân Đồn"


def test_embedding_model_encode_query_and_passage():
    with patch("app.services.embedding.SentenceTransformer") as mock_st_cls:
        mock_st = MagicMock()
        mock_st_cls.return_value = mock_st
        mock_st.encode.return_value = np.zeros(768, dtype=np.float32)

        model = EmbeddingModel(model_name="intfloat/multilingual-e5-base")

        vec_query = model.encode_query("phòng trọ thủ đức")
        assert vec_query.shape == (768,)
        mock_st.encode.assert_called_with(
            "query: phòng trọ thủ đức",
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

        vec_doc = model.encode_passage("phòng mới xây")
        assert vec_doc.shape == (768,)
        mock_st.encode.assert_called_with(
            "passage: phòng mới xây",
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
