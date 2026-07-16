package com.ssafy.api.service;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceRepository;
import com.ssafy.db.repository.ConferenceHistoryRepository;
import com.ssafy.db.repository.UserRepository;
import com.ssafy.db.repository.UserRepositorySupport;
import com.ssafy.db.repository.UserConferenceRepository;

@Service("userService")
public class UserServiceImpl implements UserService {
    @Autowired
    UserRepository userRepository;

    @Autowired
    UserRepositorySupport userRepositorySupport;

    @Autowired
    ConferenceRepository conferenceRepository;

    @Autowired
    UserConferenceRepository userConferenceRepository;

    @Autowired
    ConferenceHistoryRepository conferenceHistoryRepository;

    @Autowired
    PasswordEncoder passwordEncoder;

    @Override
    @Transactional
    public User createUser(UserRegisterPostReq userRegisterInfo) {
        User user = new User();
        user.setDepartment(userRegisterInfo.getDepartment());
        user.setPosition(userRegisterInfo.getPosition());
        user.setName(userRegisterInfo.getName());
        user.setUserId(userRegisterInfo.getUserId());
        user.setPassword(passwordEncoder.encode(userRegisterInfo.getPassword()));
        return userRepository.save(user);
    }

    @Override
    @Transactional(readOnly = true)
    public User getUserByUserId(String userId) {
        return userRepositorySupport.findUserByUserId(userId).orElse(null);
    }

    @Override
    @Transactional(readOnly = true)
    public boolean existsByUserId(String userId) {
        return userRepositorySupport.findUserByUserId(userId).isPresent();
    }

    @Override
    @Transactional
    public User updateUser(String userId, UserUpdatePatchReq userUpdateInfo) {
        User user = getUserByUserId(userId);
        if (user == null) return null;
        // PATCH 부분 업데이트: 요청에 담긴(null 아닌) 필드만 덮어쓴다.
        if (userUpdateInfo.getDepartment() != null) {
            user.setDepartment(userUpdateInfo.getDepartment());
        }
        if (userUpdateInfo.getPosition() != null) {
            user.setPosition(userUpdateInfo.getPosition());
        }
        if (userUpdateInfo.getName() != null) {
            user.setName(userUpdateInfo.getName());
        }
        return userRepository.save(user);
    }

    @Override
    @Transactional
    public void deleteUser(String userId) {
        User user = getUserByUserId(userId);
        if (user != null) {
            // 소유한 회의만 조회해 관련 참여/이력 정리 (findAll 전체 로딩 제거).
            for (Conference conference : conferenceRepository.findByOwnerId(user.getId())) {
                userConferenceRepository.deleteByConferenceId(conference.getId());
                conferenceHistoryRepository.deleteByConferenceId(conference.getId());
            }
            conferenceRepository.deleteByOwnerId(user.getId());
            userConferenceRepository.deleteByUserId(user.getId());
            conferenceHistoryRepository.deleteByUserId(user.getId());
            userRepository.delete(user);
        }
    }
}
