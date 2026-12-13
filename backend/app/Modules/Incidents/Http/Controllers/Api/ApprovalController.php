<?php

namespace App\Modules\Incidents\Http\Controllers\Api;

use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Http\Requests\DecideApprovalRequest;
use App\Modules\Incidents\Http\Requests\ListApprovalsRequest;
use App\Modules\Incidents\Http\Requests\ShowApprovalRequest;
use App\Modules\Incidents\Http\Resources\ApprovalDetailResource;
use App\Modules\Incidents\Http\Resources\ApprovalListResource;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Services\ApprovalDecisionService;
use App\Modules\Incidents\Services\ApprovalListService;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;
use Illuminate\Support\Facades\Gate;

class ApprovalController
{
    public function __construct(
        private readonly ApprovalListService $listService,
        private readonly ApprovalDecisionService $decisionService,
    ) {}

    public function index(ListApprovalsRequest $request): AnonymousResourceCollection
    {
        $user = $request->user();

        abort_unless($user instanceof HasRole, 403);

        return ApprovalListResource::collection(
            $this->listService->paginate($user, $request->validated())
        );
    }

    public function show(ShowApprovalRequest $request): ApprovalDetailResource
    {
        $approval = Approval::query()
            ->with('incident:id,title,type,severity,status,component,environment')
            ->findOrFail($request->approvalId());

        Gate::authorize('view', $approval);

        return new ApprovalDetailResource($approval);
    }

    public function decide(DecideApprovalRequest $request): ApprovalDetailResource
    {
        $user = $request->user();

        abort_unless($user instanceof HasRole, 403);

        $validated = $request->validated();

        $approval = $this->decisionService->decide(
            $request->approvalId(),
            $user,
            ApprovalStatus::from($validated['decision']),
            $validated['comment'] ?? null,
            $request,
        );

        return new ApprovalDetailResource($approval);
    }
}
