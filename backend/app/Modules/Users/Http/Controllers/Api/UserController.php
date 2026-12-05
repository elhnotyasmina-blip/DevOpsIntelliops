<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ListUsersRequest;
use App\Modules\Users\Http\Requests\ShowUserRequest;
use App\Modules\Users\Http\Resources\UserDetailResource;
use App\Modules\Users\Http\Resources\UserListResource;
use App\Modules\Users\Models\User;
use App\Modules\Users\Services\UserListService;
use Illuminate\Http\JsonResponse;

class UserController
{
    public function __construct(
        private readonly UserListService $service,
    ) {}

    public function index(ListUsersRequest $request): JsonResponse
    {
        $users = $this->service->paginate($request->validated());

        return response()->json([
            'data' => UserListResource::collection(
                $users->getCollection()
            )->resolve($request),

            'meta' => [
                'current_page' => $users->currentPage(),
                'per_page' => $users->perPage(),
                'total' => $users->total(),
                'last_page' => $users->lastPage(),
            ],

            'counts' => $this->service->counts(),
        ]);
    }

    public function show(ShowUserRequest $request, string $user): JsonResponse
    {
        $target = User::query()
            ->with('creator')
            ->findOrFail($user);

        return response()->json([
            'data' => (new UserDetailResource($target))->resolve($request),
        ]);
    }
}
