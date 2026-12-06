<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ListUsersRequest;
use App\Modules\Users\Http\Requests\ShowUserRequest;
use App\Modules\Users\Http\Requests\UpdateUserRequest;
use App\Modules\Users\Http\Resources\UserDetailResource;
use App\Modules\Users\Http\Resources\UserListResource;
use App\Modules\Users\Models\User;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Modules\Users\Services\UserListService;
use App\Modules\Users\Services\UserUpdateService;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Validation\ValidationException;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;

class UserController
{
    public function __construct(
        private readonly UserListService $service,
        private readonly UserUpdateService $updateService,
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

    public function update(UpdateUserRequest $request, string $user): JsonResponse
    {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        try {
            $result = $this->updateService->update(
                $user,
                $request->validated(),
                $admin,
                $request,
            );
        } catch (UniqueConstraintViolationException $exception) {
            $email = $request->validated('email');

            if (
                $email === null
                || ! User::query()
                    ->where('email', $email)
                    ->where('id', '!=', $user)
                    ->exists()
            ) {
                throw $exception;
            }

            throw ValidationException::withMessages([
                'email' => ['The email has already been taken.'],
            ]);
        }

        $target = $result['user'];
        $token = $result['token'];

        $invitationSent = null;
        $message = 'User updated successfully.';

        if ($token !== null) {
            try {
                $target->notify(
                    new UserInvitationNotification($token)
                );

                $invitationSent = true;
            } catch (TransportExceptionInterface) {
                $invitationSent = false;

                $message = 'User updated, but the invitation email could not be sent.';
            }
        }

        $target->load('creator');

        return response()->json([
            'message' => $message,
            'data' => (new UserDetailResource($target))->resolve($request),
            'invitation_sent' => $invitationSent,
        ], 200);
    }
}
