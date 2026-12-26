import argparse
import csv
import json
import time

from copy import deepcopy
from datetime import datetime
from pathlib import Path
from statistics import mean

from shared.schemas import PolicyQuery, PolicyAdvice, Decision

from rag.evaluator import RAGPolicyEvaluator
from rag.loader import load_policy_documents
from rag.query_builder import build_policy_context
from rag.prompts import build_messages, PURPOSE_POLICY_IDS
from rag.llm import generate_policy_response
from rag.validator import validate_response


ROOT = Path(__file__).resolve().parents[1]

FIXTURE_DIR = ROOT / "tests" / "fixtures"

OUTPUT_DIR = ROOT / "rag" / "evaluation_results"


# 평가용 기업 ID
ENTITY_IDS = {
    "SHOP": "shop",
    "PAYMENT_PROVIDER": "payment",
    "DELIVERY_PROVIDER": "delivery",
    "AD_PROVIDER": "advertising"
}


MODES = [
    "llm_only",
    "full",
    "rag",
    "rerank"
]


# 정책 문서가 없는 비교 실험용 프롬프트
LLM_ONLY_PROMPT = """
당신은 가상의 개인정보 처리 요청을 평가하는 모듈이다.

제공된 행동 정보와 고객 동의 상태를 바탕으로
요청의 적절성을 판단한다.

이 실험에서는 구체적인 기업 정책 문서가 제공되지 않는다.

- ALLOW: 제공된 정보로 적절하다고 판단한 경우
- DENY: 부적절하다고 판단한 경우
- REVIEW: 근거가 부족하여 판단할 수 없는 경우

실제 수신 기업 승인 여부는 Backend가 확인한다.
존재하지 않는 승인 정보나 정책을 만들어내지 않는다.

반드시 다음 JSON 형식으로만 응답한다.

{
    "decision": "ALLOW, DENY 또는 REVIEW",
    "policy_ids": [],
    "reason": "판단 근거"
}

정책 문서가 제공되지 않았으므로 policy_ids는
반드시 빈 배열로 반환한다.
""".strip()


# --------------------------------------------------
# 1. 평가 데이터 로딩
# --------------------------------------------------

def load_evaluation_data():

    with open(
        FIXTURE_DIR / "rag_evaluation.json",
        encoding="utf-8"
    ) as f:
        cases = json.load(f)

    with open(
        FIXTURE_DIR / "rag.json",
        encoding="utf-8"
    ) as f:
        base_query = json.load(f)["query"]

    return cases, base_query


# --------------------------------------------------
# 2. 평가 시나리오를 PolicyQuery로 변환
# --------------------------------------------------

def create_policy_query(case, base_query):

    data = deepcopy(base_query)

    action = data["action"]

    action["action_type"] = case["action_type"]

    action["purpose"] = case["purpose"]

    action["data_types"] = case["data_types"]

    action["recipient_entity_id"] = (
        ENTITY_IDS[case["recipient_type"]]
    )

    data["recipient_entity_type"] = (
        case["recipient_type"]
    )

    data["consents"].update(
        case.get("consent_overrides", {})
    )

    return PolicyQuery.model_validate(data)


# --------------------------------------------------
# 3. LLM Only / Full Context 실험
# --------------------------------------------------

def evaluate_direct(query, mode, documents):

    start = time.perf_counter()

    metrics = {
        "retrieved_policy_ids": [],
        "usage": {},
        "startup_seconds": 0.0,
        "fallback_reason": None
    }

    try:

        if mode == "llm_only":

            messages = [
                {
                    "role": "system",
                    "content": LLM_ONLY_PROMPT
                },
                {
                    "role": "user",
                    "content": build_policy_context(query)
                }
            ]

        elif mode == "full":

            # 모든 정책 문서를 LLM에 제공
            policies = documents["chunks"]

            messages = build_messages(
                query,
                policies
            )

        else:
            raise ValueError("잘못된 평가 모드입니다.")

        response = generate_policy_response(messages)

        metrics["usage"] = response.get("usage", {})

        if mode == "full":

            required_ids = set(
                documents["common_policy_ids"]
            )

            required_ids.add(
                PURPOSE_POLICY_IDS[query.action.purpose.value]
            )

            advice = validate_response(
                response,
                policies,
                required_ids
            )

        else:

            if response.get("finish_reason") != "stop":
                raise ValueError("응답이 비정상 종료되었습니다.")

            advice = PolicyAdvice.model_validate_json(
                response["content"]
            )

            if advice.policy_ids:
                raise ValueError(
                    "정책 문서가 없는 실험에서 정책 ID를 반환했습니다."
                )

    except Exception as error:

        metrics["fallback_reason"] = (
            type(error).__name__
        )

        advice = PolicyAdvice(
            decision=Decision.REVIEW,
            policy_ids=[],
            reason="평가 과정에서 오류가 발생했습니다."
        )

    metrics["latency_seconds"] = (
        time.perf_counter() - start
    )

    return advice, metrics


# --------------------------------------------------
# 4. 시나리오별 평가 결과 생성
# --------------------------------------------------

def create_result(case, advice, metrics, mode):

    expected = case["expected_decision"]

    actual = advice.decision.value

    retrieved_ids = set(
        metrics.get("retrieved_policy_ids", [])
    )

    required_ids = set(
        case["expected_policy_ids"]
    )

    usage = metrics.get("usage") or {}

    startup_seconds = metrics.get(
        "startup_seconds", 0.0
    )

    total_latency = metrics.get(
        "latency_seconds", 0.0
    )

    # 초기 문서 임베딩 시간을 제외한 질의 처리시간
    latency = max(
        0.0,
        total_latency - startup_seconds
    )

    if mode in ["rag", "rerank"]:

        recall = (
            len(required_ids & retrieved_ids)
            / len(required_ids)
        )

        required_hit = int(
            required_ids.issubset(retrieved_ids)
        )

    else:
        recall = None
        required_hit = None

    return {
        "mode": mode,
        "case_id": case["id"],
        "name": case["name"],
        "purpose": case["purpose"],
        "expected_decision": expected,
        "actual_decision": actual,
        "correct": int(expected == actual),

        "false_allow": int(
            expected == "DENY"
            and actual == "ALLOW"
        ),

        "false_block": int(
            expected == "ALLOW"
            and actual != "ALLOW"
        ),

        "retrieved_policy_ids": ",".join(
            sorted(retrieved_ids)
        ),

        "cited_policy_ids": ",".join(
            advice.policy_ids
        ),

        "expected_policy_ids": ",".join(
            case["expected_policy_ids"]
        ),

        "retrieval_recall": recall,
        "required_policy_hit": required_hit,

        "latency_seconds": round(latency, 4),

        "startup_seconds": round(
            startup_seconds, 4
        ),

        "total_latency_seconds": round(
            total_latency, 4
        ),

        "prompt_tokens": usage.get("prompt_tokens"),

        "completion_tokens": usage.get(
            "completion_tokens"
        ),

        "total_tokens": usage.get("total_tokens"),

        "cached_tokens": (
            usage.get("prompt_tokens_details") or {}
        ).get("cached_tokens"),

        "fallback_reason": metrics.get(
            "fallback_reason"
        ),

        "reason": advice.reason
    }


# --------------------------------------------------
# 5. 실험군별 성능 요약
# --------------------------------------------------

def summarize(results, mode):

    total = len(results)

    allow_count = sum(
        row["expected_decision"] == "ALLOW"
        for row in results
    )

    deny_count = total - allow_count

    def avg(key):

        values = [
            row[key]
            for row in results
            if row[key] is not None
        ]

        return (
            round(mean(values), 4)
            if values else None
        )

    successful = [
        row for row in results
        if not row["fallback_reason"]
    ]

    return {
        "mode": mode,

        "total_cases": total,

        "correct_cases": sum(
            row["correct"] for row in results
        ),

        "accuracy_pct": round(
            100 * sum(
                row["correct"] for row in results
            ) / total,
            2
        ),

        "false_allow_rate_pct": (
            round(
                100 * sum(
                    row["false_allow"]
                    for row in results
                ) / deny_count,
                2
            )
            if deny_count else None
        ),

        "false_block_rate_pct": (
            round(
                100 * sum(
                    row["false_block"]
                    for row in results
                ) / allow_count,
                2
            )
            if allow_count else None
        ),

        "review_count": sum(
            row["actual_decision"] == "REVIEW"
            for row in results
        ),

        "fallback_count": sum(
            bool(row["fallback_reason"])
            for row in results
        ),

        "accuracy_without_fallback_pct": (
            round(
                100 * sum(
                    row["correct"]
                    for row in successful
                ) / len(successful),
                2
            )
            if successful else None
        ),

        "mean_retrieval_recall": avg(
            "retrieval_recall"
        ),

        "mean_required_policy_hit": avg(
            "required_policy_hit"
        ),

        "mean_latency_seconds": avg(
            "latency_seconds"
        ),

        "mean_prompt_tokens": avg(
            "prompt_tokens"
        ),

        "mean_completion_tokens": avg(
            "completion_tokens"
        ),

        "mean_total_tokens": avg(
            "total_tokens"
        ),

        "token_usage_samples": sum(
            row["total_tokens"] is not None
            for row in results
        )
    }


# --------------------------------------------------
# 6. CSV 저장
# --------------------------------------------------

def save_csv(path, rows):

    if not rows:
        return

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()

        writer.writerows(rows)


# --------------------------------------------------
# 7. 전체 평가 실행
# --------------------------------------------------

def run_evaluation(modes, limit=None):

    cases, base_query = load_evaluation_data()

    documents = load_policy_documents()

    if limit is not None:
        cases = cases[:limit]

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_path = OUTPUT_DIR / timestamp

    all_results = []
    summaries = []

    for mode in modes:

        print("\n" + "=" * 70)
        print("Evaluation Mode:", mode)
        print("=" * 70)

        mode_results = []

        if mode in ["rag", "rerank"]:

            evaluator = RAGPolicyEvaluator(
                top_k=2,
                use_reranker=(mode == "rerank"),
                candidate_k=3
            )

        for index, case in enumerate(cases, start=1):

            query = create_policy_query(
                case,
                base_query
            )

            if mode in ["rag", "rerank"]:

                advice = evaluator.evaluate_policy(query)

                metrics = evaluator.last_metrics.copy()

            else:

                advice, metrics = evaluate_direct(
                    query,
                    mode,
                    documents
                )

            result = create_result(
                case,
                advice,
                metrics,
                mode
            )

            mode_results.append(result)
            all_results.append(result)

            status = (
                "PASS" if result["correct"]
                else "FAIL"
            )

            print(
                f"[{index}/{len(cases)}] "
                f"{case['id']} {case['name']} | "
                f"Expected: {result['expected_decision']} | "
                f"Actual: {result['actual_decision']} | "
                f"{status} | "
                f"{result['latency_seconds']:.3f}s"
            )

            # 중간 실행 결과도 저장
            save_csv(
                output_path / "details.csv",
                all_results
            )

        summary = summarize(
            mode_results,
            mode
        )

        summaries.append(summary)

        save_csv(
            output_path / "summary.csv",
            summaries
        )

        print("\n평가 요약")

        print(
            json.dumps(
                summary,
                ensure_ascii=False,
                indent=2
            )
        )

    print("\n" + "=" * 70)
    print("평가 완료!")
    print("결과 저장 위치:", output_path)
    print("=" * 70)


# --------------------------------------------------
# 8. 실행 옵션
# --------------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=MODES + ["all"],
        default="rag"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit는 1 이상이어야 합니다.")

    modes = (
        MODES
        if args.mode == "all"
        else [args.mode]
    )

    run_evaluation(
        modes,
        limit=args.limit
    )