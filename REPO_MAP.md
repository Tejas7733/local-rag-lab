# REPO_MAP (auto-generated, signatures only)
Regenerate: python scripts/repo_map.py
Read this + named files only. Do not explore.

## apps\api\app\api\health.py
class HealthResponse(BaseModel)  # L11
class DetailedHealthResponse(HealthResponse)  # L19
async def health_check() -> HealthResponse  # L27
async def detailed_health_check() -> DetailedHealthResponse  # L44
async def readiness_check() -> HealthResponse  # L87
## apps\api\app\core\config.py
class Settings(BaseSettings)  # L7
## apps\api\app\db\models.py
class IngestionStage(str, Enum)  # L8
class IngestionStatus(str, Enum)  # L20
class Document()  # L29
class ParentChunk()  # L41
class Chunk()  # L54
class IngestionJob()  # L70
## apps\api\app\db\session.py
class Database()  # L11
  def __init__(self, dsn: str) -> None  # L14
  async def connect(self) -> None  # L18
  async def disconnect(self) -> None  # L32
  async def connection(self) -> AsyncGenerator[AsyncConnection, None]  # L39
  async def transaction(self) -> AsyncGenerator[AsyncConnection, None]  # L47
## apps\api\app\main.py
async def lifespan(app: FastAPI)  # L14
def create_app() -> FastAPI  # L23
## apps\api\app\services\chunker.py
class ChunkConfig()  # L10
  def __post_init__(self) -> None  # L18
class ChildChunk()  # L30
class ParentChunk()  # L40
def _count_tokens(text: str) -> int  # L50
def _windows(text: str, size: int, overlap: int)  # L55
def chunk_document(text: str, config: ChunkConfig) -> list[ParentChunk]  # L67
## apps\api\app\services\document_parser.py
class DocumentParseError(Exception)  # L12
def parse_document(file_path: Path) -> str  # L16
## apps\api\app\services\embedder.py
class EmbeddingResult()  # L21
def load_embedder_role(config_path: Path) -> tuple[str, int]  # L29
def _stable_vector(text: str, dim: int) -> list[float]  # L37
class FakeEmbedder()  # L45
  def __init__(self, model: str | None, dim: int | None) -> None  # L48
  def embed(self, text: str) -> EmbeddingResult  # L57
  def embed_many(self, texts: list[str]) -> list[EmbeddingResult]  # L65
## apps\api\app\services\ingest_scanner.py
class ScanResult()  # L23
class IngestScanner()  # L34
  def __init__(self, corpus_path: str) -> None  # L37
  async def compute_sha256(self, file_path: Path) -> str  # L40
  async def get_file_info(self, file_path: Path) -> tuple[int, datetime]  # L49
  async def upsert_document(self, scan_result: ScanResult) -> tuple[Document, bool]  # L54
  async def create_ingestion_job(self, files_total: int) -> IngestionJob  # L85
  async def update_ingestion_job(self, job_id: UUID, stage: IngestionStage | None, status: IngestionStatus | None, error_message: str | None, files_processed: int | None, files_deduped: int | None, chunks_created: int | None, completed_at: datetime | None) -> IngestionJob  # L119
  async def get_ingestion_job(self, job_id: UUID) -> IngestionJob  # L153
  async def scan_files(self) -> AsyncGenerator[Path, None]  # L177
  async def count_files(self) -> int  # L183
  async def process_file(self, file_path: Path, job_id: UUID) -> ScanResult  # L190
  async def run_ingestion(self) -> IngestionJob  # L216
## apps\api\app\services\real_embedder.py
class RealEmbeddingResult()  # L20
def load_embedder_role(config_path: Path) -> tuple[str, int, str]  # L28
class RealEmbedder()  # L42
  def __init__(self, model: str | None, dim: int | None, device: str) -> None  # L45
  def model_obj(self) -> SentenceTransformer  # L58
  def embed(self, text: str) -> RealEmbeddingResult  # L70
  def embed_many(self, texts: list[str]) -> list[RealEmbeddingResult]  # L79
## apps\api\app\services\storage.py
async def store_parent(conn, document_id, content: str, token_count: int, char_start: int, char_end: int)  # L16
async def store_chunk(conn, parent_id, content: str, embedding: EmbeddingResult, token_count: int, char_start: int, char_end: int)  # L39
async def store_document(conn, document_id, text: str, config: ChunkConfig, embedder) -> int  # L67
## apps\api\tests\conftest.py
async def clean_db_tables()  # L16
def pytest_configure(config)  # L25
def event_loop_policy()  # L34
## apps\api\tests\test_chunker.py
def _long_text() -> str  # L5
def test_deterministic()  # L9
def test_empty_text_returns_none()  # L15
def test_parent_char_bounds()  # L19
def test_parent_overlap()  # L30
def test_child_char_bounds_within_parent()  # L42
def test_child_overlap()  # L54
def test_token_count_deterministic()  # L67
def test_invalid_config_raises()  # L77
def test_child_chunk_and_parent_chunk_types()  # L93
## apps\api\tests\test_dedupe.py
def temp_corpus()  # L12
def scanner(temp_corpus)  # L33
async def test_compute_sha256(scanner)  # L39
async def test_upsert_document_new(scanner)  # L49
async def test_upsert_document_dedupe(scanner)  # L75
async def test_full_ingestion_deduplication(scanner)  # L103
async def test_ingestion_job_tracking(scanner)  # L139
async def test_ingestion_job_failure(scanner)  # L179
def _datetime_now(self)  # L196
## apps\api\tests\test_document_parser.py
def corpus()  # L11
def test_parse_txt(corpus)  # L19
def test_parse_md(corpus)  # L23
def test_parse_pdf_round_trip(tmp_path)  # L28
def test_parse_corrupt_raises_no_crash(tmp_path)  # L37
def test_parse_unsupported_raises(tmp_path)  # L44
## apps\api\tests\test_embedder.py
def test_load_embedder_role_reads_config()  # L5
def test_embedder_defaults_from_config()  # L11
def test_embed_deterministic()  # L17
def test_embed_result_shape()  # L24
def test_different_texts_different_vectors()  # L33
def test_vector_unit_normalized()  # L40
def test_embed_many()  # L47
## apps\api\tests\test_health.py
async def test_health_check() -> None  # L10
async def test_readiness_check_without_db() -> None  # L23
async def test_detailed_health_check_without_db() -> None  # L41
## apps\api\tests\test_real_embedder.py
def test_load_embedder_role_matches_schema()  # L5
def test_real_embed_1024_dims()  # L12
## apps\api\tests\test_storage.py
async def test_store_parent_and_chunk_with_embedding()  # L13
async def test_chunk_fts_searchable()  # L64
async def test_store_twice_no_duplication()  # L107
## scripts\apply_schema.py
def run_psql(args: list[str], stdin: bytes | None) -> str  # L26
def main() -> None  # L33
## scripts\repo_map.py
def sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str  # L17
def map_file(path: Path, root: Path) -> list[str]  # L33
def main() -> int  # L51
