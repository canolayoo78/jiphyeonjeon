package com.ssafy.api.service;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.db.entity.User;

public interface UserService {
    User createUser(UserRegisterPostReq userRegisterInfo);
    User getUserByUserId(String userId);
    boolean existsByUserId(String userId);
    User updateUser(String userId, UserUpdatePatchReq userUpdateInfo);
    void deleteUser(String userId);
    User getUserById(Long userId);
}
