<?php

namespace App\Modules\Notifications\Http\Controllers\Api;

use App\Modules\Notifications\Http\Requests\ListNotificationsRequest;
use App\Modules\Notifications\Http\Requests\NotificationRequest;
use App\Modules\Notifications\Http\Resources\NotificationResource;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Notifications\Services\NotificationInbox;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;
use Illuminate\Support\Facades\Gate;

class NotificationController
{
    public function __construct(private readonly NotificationInbox $inbox) {}

    public function index(ListNotificationsRequest $request): AnonymousResourceCollection
    {
        return NotificationResource::collection(
            $this->inbox->paginate($this->user($request), $request->validated())
        );
    }

    public function unreadCount(Request $request): JsonResponse
    {
        return $this->unreadCountResponse($this->user($request));
    }

    public function show(NotificationRequest $request): NotificationResource
    {
        $notification = NotificationLog::query()->findOrFail($request->notificationId());

        Gate::authorize('view', $notification);

        return new NotificationResource($this->inbox->find($notification));
    }

    public function markAsRead(NotificationRequest $request): NotificationResource
    {
        $notification = NotificationLog::query()->findOrFail($request->notificationId());

        Gate::authorize('markAsRead', $notification);

        $this->inbox->markAsRead($notification);

        return new NotificationResource($this->inbox->find($notification));
    }

    public function markAllAsRead(Request $request): JsonResponse
    {
        $user = $this->user($request);

        $this->inbox->markAllAsRead($user);

        return $this->unreadCountResponse($user);
    }

    private function unreadCountResponse(HasRole $user): JsonResponse
    {
        return response()->json(['data' => ['unread_count' => $this->inbox->unreadCount($user)]]);
    }

    private function user(Request $request): HasRole
    {
        $user = $request->user();

        abort_unless($user instanceof HasRole, 403);

        return $user;
    }
}
